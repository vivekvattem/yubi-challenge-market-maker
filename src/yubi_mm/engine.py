import heapq
import time
from collections import deque
from .model import Config, Event, Ledger, Order
from .strategy import State, quotes
from .volatility import GJRForecast

class Engine:
    def __init__(self, policy='fixed', config=None):
        self.policy, self.config = policy, config or Config()
        self.ledger = Ledger()
        self.orders = {}
        self.queue = []
        self.serial = 0
        self.now = 0
        self.bid = self.ask = 0
        self.book_ts = -10**12
        self.mids = deque(maxlen=self.config.feature_window)
        self.flow = deque(maxlen=self.config.feature_window)
        self.seen_events = {}
        self.decisions = []
        self.equity = []
        self.mid_history = []
        self.event_ns = []
        self.submitted_qty = 0
        self.suppressed = 0
        self.breaches = 0
        self.gjr = GJRForecast() if policy == 'gjr_garch' else None

    def exposure(self, side):
        return sum(o.remaining for o in self.orders.values() if o.side == side and o.status in ('pending', 'live'))

    def assert_invariants(self):
        c, p = self.config, self.ledger.position
        assert p + self.exposure(1) <= c.limit
        assert p - self.exposure(-1) >= -c.limit
        active = [o for o in self.orders.values() if o.status in ('pending', 'live')]
        bids = [o.price for o in active if o.side == 1]
        asks = [o.price for o in active if o.side == -1]
        assert not bids or not asks or max(bids) < min(asks)
        assert all(0 <= o.remaining <= o.qty for o in self.orders.values())
        assert self.ledger.position == sum(f.side * f.qty for f in self.ledger.fills)
        assert self.ledger.cash == sum(-f.side * f.price * f.qty * 10000 - f.fee for f in self.ledger.fills)

    def _schedule(self, ts, kind, oid):
        self.serial += 1
        heapq.heappush(self.queue, (ts, 1, self.serial, kind, oid))

    def cancel(self, order):
        if order.status in ('pending', 'live') and not order.canceling:
            order.canceling = True
            self._schedule(self.now + self.config.cancel_latency, 'cancel', order.oid)

    def submit(self, side, price, qty):
        c = self.config
        if side not in (-1, 1) or any(type(v) is not int for v in (side, price, qty)) or min(price, qty) <= 0:
            return None
        room = c.limit - side * self.ledger.position - self.exposure(side)
        qty = min(qty, room)
        if qty <= 0:
            return None
        if any(o.side == -side and o.status in ('pending', 'live') and side * (price - o.price) >= 0 for o in self.orders.values()):
            return None
        oid = len(self.orders) + 1
        order = Order(oid, side, price, qty, qty, queue=c.queue_ahead)
        self.orders[oid] = order
        self.submitted_qty += qty
        self._schedule(self.now + c.ack_latency, 'ack', oid)
        return order

    def _decide(self):
        changes = [abs(b - a) / 2 for a, b in zip(self.mids, list(self.mids)[1:])]
        vol = sum(changes) / len(changes) if changes else 0.0
        if self.gjr is not None:
            vol = self.gjr.forecast(vol)
        total = sum(abs(x) for x in self.flow)
        imbalance = sum(self.flow) / total if total else 0.0
        fresh = self.now - self.book_ts <= self.config.stale_after
        state = State(self.now, self.bid, self.ask, self.ledger.position, vol, imbalance, fresh)
        desired = quotes(self.policy, state, self.config)
        self.decisions.append((self.now, tuple(desired)))
        if not desired:
            self.suppressed += 1
        for order in list(self.orders.values()):
            if order.status in ('pending', 'live') and not any((order.side, order.price) == (s, p) for s, p, q in desired):
                self.cancel(order)
        for side, price, qty in desired:
            if not any(o.side == side and o.status in ('pending', 'live') for o in self.orders.values()):
                self.submit(side, price, qty)

    def _external(self, event):
        if event.kind == 'book':
            source_ts = event.ts if event.source_ts is None else event.source_ts
            if source_ts >= self.book_ts:
                self.bid, self.ask, self.book_ts = event.bid, event.ask, source_ts
                self.mids.append(self.bid + self.ask)
                self.mid_history.append((self.now, self.bid + self.ask))
                if self.gjr is not None:
                    self.gjr.observe(source_ts, self.bid + self.ask)
        elif event.kind == 'trade':
            self.flow.append(event.side * event.qty)
            available = event.qty
            active = sorted((o for o in self.orders.values() if o.status == 'live' and o.side == -event.side), key=lambda o: (-o.side * o.price, o.oid))
            for order in active:
                # Strict trade-through only: touches don't imply queue execution.
                if available <= 0 or event.side * (event.price - order.price) <= 0:
                    continue
                consumed = min(order.queue, available)
                order.queue -= consumed
                available -= consumed
                qty = min(order.remaining, available)
                if qty:
                    self.ledger.apply(order, f'{event.seq}:{order.oid}', self.now, qty, self.config.fee_bps)
                    available -= qty

    def run(self, events):
        validated = []
        batch_seen = dict(self.seen_events)
        for event in events:
            event.validate()
            prior = batch_seen.get(event.seq)
            if prior is not None:
                if event != prior:
                    raise ValueError('conflicting sequence identifier')
                continue
            if event.ts < self.now:
                raise ValueError('event predates processed clock')
            batch_seen[event.seq] = event
            validated.append(event)
        self.seen_events = batch_seen
        for event in validated:
            heapq.heappush(self.queue, (event.ts, 0, event.seq, 'external', event))
        while self.queue:
            start = time.perf_counter_ns()
            ts, _, _, kind, payload = heapq.heappop(self.queue)
            self.now = ts
            if kind == 'external':
                self._external(payload)
                self._decide()
            else:
                order = self.orders[payload]
                if kind == 'cancel' and order.status in ('pending', 'live'):
                    order.status = 'canceled'
                elif kind == 'ack' and order.status == 'pending':
                    unsafe = (self.now - self.book_ts > self.config.stale_after
                              or (order.side == 1 and order.price >= self.ask)
                              or (order.side == -1 and order.price <= self.bid))
                    order.status = 'rejected' if unsafe else 'live'
                # Don't create orders on final acknowledgments; external timers drive recovery.
            self.assert_invariants()
            if self.bid:
                self.equity.append((ts, self.ledger.cash + self.ledger.position * (self.bid + self.ask) * 5000, self.ledger.position))
            self.event_ns.append(time.perf_counter_ns() - start)
        return self
