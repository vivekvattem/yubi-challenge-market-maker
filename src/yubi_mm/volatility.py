"""Causal, fixed-parameter GJR-GARCH experiment; no per-event optimizer."""
from dataclasses import dataclass
from math import isfinite, sqrt

@dataclass(frozen=True)
class GJRParameters:
    # Tick-change units, not decimal daily returns from VCFA/Veyra.
    omega: float = 0.02
    alpha: float = 0.08
    gamma: float = 0.08
    beta: float = 0.84
    interval: int = 5
    warmup: int = 20
    max_variance: float = 25.0

    def __post_init__(self):
        values = (self.omega, self.alpha, self.gamma, self.beta, self.max_variance)
        if any(isinstance(x, bool) or not isfinite(x) or x < 0 for x in values):
            raise ValueError('nonnegative finite GJR parameters required')
        if self.omega <= 0 or self.max_variance <= 0 or self.alpha + .5 * self.gamma + self.beta >= 1:
            raise ValueError('positive stationary variance required')
        if any(type(x) is not int or x <= 0 for x in (self.interval, self.warmup)):
            raise ValueError('positive integer interval and warmup required')

class GJRForecast:
    def __init__(self, parameters=None):
        self.parameters = parameters or GJRParameters()
        self.ts = None
        self.mid2 = None
        self.observations = 0
        self.variance = self._initial()

    def _initial(self):
        p = self.parameters
        return min(p.max_variance, p.omega / (1 - p.alpha - .5*p.gamma - p.beta))

    def observe(self, ts, mid2):
        if type(ts) is not int or ts < 0 or type(mid2) is not int or mid2 <= 0:
            raise ValueError('integer source time and positive doubled mid required')
        p = self.parameters
        # Only grid-aligned source books enter this experimental model.
        if ts % p.interval or (self.ts is not None and ts <= self.ts):
            return
        if self.ts is None or ts - self.ts != p.interval:
            self.observations = 0
            self.variance = self._initial()
        else:
            # Bound before float conversion/squaring to avoid overflow on malformed scale.
            delta2 = max(-1000000, min(1000000, mid2 - self.mid2))
            shock = delta2 / 2
            self.variance = min(p.max_variance, p.omega + (p.alpha + p.gamma*(shock < 0))*shock*shock + p.beta*self.variance)
            self.observations += 1
        self.ts, self.mid2 = ts, mid2

    def forecast(self, fallback):
        return sqrt(self.variance) if self.observations >= self.parameters.warmup else fallback
