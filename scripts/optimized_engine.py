"""Research engine: active-order indexes and incremental ledger reconciliation.

Core Engine remains the behavioral oracle. Every event checks current exposure,
self-crossing and monetary totals. Full historical audits run periodically and at
replay completion. The writer owns order/ledger mutations; audit_full also detects
external tampering with historical records. No strategy/fee/fill rule is changed.
"""
from yubi_mm import engine as core
from yubi_mm.model import Ledger, Order
from yubi_mm.strategy import State


class ReconciledLedger(Ledger):
    def __init__(self, on_fill):
        super().__init__()
        self._on_fill = on_fill
        self.expected_cash = 0
        self.expected_position = 0
        self.expected_fees = 0
        self.expected_fills = 0

    def apply(self, order, fid, ts, qty, fee_bps):
        applied = super().apply(order, fid, ts, qty, fee_bps)
        if not applied:
            return False
        # Independent conserved totals derived from the accepted immutable fill.
        fill = self.fills[-1]
        self.expected_cash -= fill.side * fill.price * fill.qty * 10000 + fill.fee
        self.expected_position += fill.side * fill.qty
        self.expected_fees += fill.fee
        self.expected_fills += 1
        self._on_fill(order, qty)
        return True


class OptimizedEngine(core.Engine):
    def __init__(self, policy='fixed', config=None, audit_interval=1024):
        if type(audit_interval) is not int or audit_interval <= 0:
            raise ValueError('audit_interval must be a positive integer')
        super().__init__(policy, config)
        self._active = {}
        self._reserved = {1: 0, -1: 0}
        self._checks = 0
        self.audit_interval = audit_interval
        self.full_audits = 0
        self.ledger = ReconciledLedger(self._after_fill)

    def _after_fill(self, order, quantity):
        if self._active.get(order.oid) is order:
            self._reserved[order.side] -= quantity
            if order.status == 'filled':
                del self._active[order.oid]

    def _sync_terminals(self):
        # Core event loop owns ack/cancel transitions; synchronize before checks.
        for oid, order in list(self._active.items()):
            if order.status not in ('pending', 'live'):
                self._reserved[order.side] -= order.remaining
                del self._active[oid]

    def exposure(self, side):
        self._sync_terminals()
        return self._reserved.get(side, 0)

    def submit(self, side, price, qty):
        if side not in (-1, 1) or any(type(v) is not int for v in (side, price, qty)) or min(price, qty) <= 0:
            return None
        self._sync_terminals()
        qty = min(qty, self.config.limit - side*self.ledger.position - self._reserved[side])
        if qty <= 0:
            return None
        if any(o.side == -side and side*(price-o.price) >= 0 for o in self._active.values()):
            return None
        oid = len(self.orders)+1
        order = Order(oid, side, price, qty, qty, queue=self.config.queue_ahead)
        self.orders[oid] = order
        self._active[oid] = order
        self._reserved[side] += qty
        self.submitted_qty += qty
        self._schedule(self.now+self.config.ack_latency, 'ack', oid)
        return order

    def _decide(self):
        # Retain feature calculation and summation order for exact quote parity.
        changes = [abs(b-a)/2 for a,b in zip(self.mids, list(self.mids)[1:])]
        vol = sum(changes)/len(changes) if changes else 0.0
        if self.gjr is not None:
            vol = self.gjr.forecast(vol)
        total = sum(abs(x) for x in self.flow)
        imbalance = sum(self.flow)/total if total else 0.0
        fresh = self.now-self.book_ts <= self.config.stale_after
        desired = core.quotes(self.policy, State(self.now, self.bid, self.ask,
                              self.ledger.position, vol, imbalance, fresh), self.config)
        self.decisions.append((self.now, tuple(desired)))
        if not desired:
            self.suppressed += 1
        self._sync_terminals()
        for order in list(self._active.values()):
            if not any((order.side,order.price) == (s,p) for s,p,q in desired):
                self.cancel(order)
        for side,price,quantity in desired:
            if not any(o.side == side for o in self._active.values()):
                self.submit(side,price,quantity)

    def _external(self, event):
        if event.kind != 'trade':
            return super()._external(event)
        self.flow.append(event.side*event.qty)
        available = event.qty
        active = sorted((o for o in self._active.values() if o.status == 'live' and o.side == -event.side),
                        key=lambda o: (-o.side*o.price, o.oid))
        for order in active:
            if available <= 0 or event.side*(event.price-order.price) <= 0:
                continue
            consumed = min(order.queue,available)
            order.queue -= consumed
            available -= consumed
            quantity = min(order.remaining,available)
            if quantity:
                self.ledger.apply(order,f'{event.seq}:{order.oid}',self.now,quantity,self.config.fee_bps)
                available -= quantity

    def assert_invariants(self):
        self._sync_terminals()
        p,c = self.ledger.position,self.config
        assert p+self._reserved[1] <= c.limit
        assert p-self._reserved[-1] >= -c.limit
        bids,asks = [],[]
        sums = {1:0,-1:0}
        for oid,o in self._active.items():
            assert self.orders[oid] is o
            assert o.status in ('pending','live') and 0 < o.remaining <= o.qty
            sums[o.side] += o.remaining
            (bids if o.side == 1 else asks).append(o.price)
        assert sums == self._reserved
        assert not bids or not asks or max(bids) < min(asks)
        ledger = self.ledger
        assert ledger.cash == ledger.expected_cash
        assert ledger.position == ledger.expected_position
        assert ledger.fees == ledger.expected_fees
        assert len(ledger.fills) == len(ledger.seen) == ledger.expected_fills
        self._checks += 1
        if self._checks % self.audit_interval == 0:
            self.audit_full()

    def audit_full(self):
        self._sync_terminals()
        active = {oid:o for oid,o in self.orders.items() if o.status in ('pending','live')}
        assert active.keys() == self._active.keys()
        for side in (1,-1):
            assert self._reserved[side] == sum(o.remaining for o in active.values() if o.side == side)
        core.Engine.assert_invariants(self)
        ledger = self.ledger
        assert ledger.fees == sum(f.fee for f in ledger.fills)
        assert {f.fid for f in ledger.fills} == ledger.seen
        self.full_audits += 1

    def run(self, events):
        super().run(events)
        self.audit_full()
        return self
