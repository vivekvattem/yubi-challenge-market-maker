from dataclasses import dataclass
from .model import Config, POLICIES

@dataclass(frozen=True)
class State:
    ts: int
    bid: int
    ask: int
    position: int
    volatility: float
    imbalance: float
    fresh: bool


def quotes(policy: str, state: State, cfg: Config) -> list[tuple[int, int, int]]:
    if policy not in POLICIES:
        raise ValueError('unknown policy')
    if not state.fresh or state.bid <= 0 or state.ask <= state.bid:
        return []
    center = (state.bid + state.ask) // 2
    if policy != 'fixed':
        center -= cfg.skew * state.position
    result = []
    for side in (1, -1):
        width, size = cfg.half_spread, cfg.size
        if policy in ('toxicity', 'gjr_garch'):
            width += min(cfg.toxicity_bound, int(state.volatility))
            # Buy aggressors endanger our ask; sell aggressors endanger our bid.
            if side * state.imbalance < -0.2:
                width += min(cfg.toxicity_bound, int(abs(state.imbalance) * cfg.toxicity_bound) + 1)
                size = max(1, size // 2)
        price = center - side * width
        # Passive quotes only; don't assume crossing orders earn maker fills.
        price = min(price, state.ask - 1) if side == 1 else max(price, state.bid + 1)
        if price > 0:
            result.append((side, price, size))
    return result
