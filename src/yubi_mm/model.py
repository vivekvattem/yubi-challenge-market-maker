from dataclasses import dataclass, field

POLICIES = ('fixed', 'inventory', 'toxicity', 'gjr_garch')
SCENARIOS = ('normal', 'informed', 'sweep', 'wide', 'stale', 'race')

@dataclass(frozen=True)
class Event:
    ts: int
    seq: int
    kind: str
    bid: int = 0
    ask: int = 0
    price: int = 0
    qty: int = 0
    side: int = 0  # aggressor: +1 buy, -1 sell
    source_ts: int | None = None

    def validate(self):
        if any(type(x) is not int for x in (self.ts, self.seq, self.bid, self.ask, self.price, self.qty, self.side)):
            raise ValueError('event fields must be integer ticks/lots/time')
        if self.ts < 0 or self.seq < 0 or self.kind not in ('book', 'trade', 'timer'):
            raise ValueError('invalid event header')
        if self.source_ts is not None and (type(self.source_ts) is not int or not 0 <= self.source_ts <= self.ts):
            raise ValueError('invalid source timestamp')
        if self.kind == 'book' and not 0 < self.bid < self.ask:
            raise ValueError('invalid book')
        if self.kind == 'trade' and (self.price <= 0 or self.qty <= 0 or self.side not in (-1, 1)):
            raise ValueError('invalid trade')

@dataclass(frozen=True)
class Config:
    limit: int = 20
    size: int = 3
    half_spread: int = 2
    skew: int = 1
    ack_latency: int = 2
    cancel_latency: int = 3
    stale_after: int = 12
    fee_bps: int = 1
    queue_ahead: int = 2
    feature_window: int = 20
    toxicity_bound: int = 5

    def __post_init__(self):
        if any(type(v) is not int or v < 0 for v in vars(self).values()):
            raise ValueError('config must contain nonnegative integers')
        if min(self.limit, self.size, self.half_spread, self.stale_after, self.feature_window) <= 0:
            raise ValueError('positive limits/window/spread required')

@dataclass
class Order:
    oid: int
    side: int
    price: int
    qty: int
    remaining: int
    status: str = 'pending'
    canceling: bool = False
    queue: int = 0

@dataclass(frozen=True)
class Fill:
    fid: str
    ts: int
    oid: int
    side: int
    price: int
    qty: int
    fee: int

@dataclass
class Ledger:
    cash: int = 0
    position: int = 0
    fees: int = 0
    fills: list[Fill] = field(default_factory=list)
    seen: set[str] = field(default_factory=set)

    def apply(self, order: Order, fid: str, ts: int, qty: int, fee_bps: int) -> bool:
        if fid in self.seen:
            return False
        if type(fee_bps) is not int or fee_bps < 0:
            raise ValueError('invalid fee rate')
        if type(qty) is not int or qty <= 0 or qty > order.remaining or order.status != 'live':
            raise ValueError('invalid fill')
        fee = (order.price * qty * fee_bps * 10000 + 9999) // 10000
        fill = Fill(fid, ts, order.oid, order.side, order.price, qty, fee)
        self.cash -= order.side * order.price * qty * 10000 + fee
        self.position += order.side * qty
        self.fees += fee
        order.remaining -= qty
        if order.remaining == 0:
            order.status = 'filled'
        self.seen.add(fid)
        self.fills.append(fill)
        return True
