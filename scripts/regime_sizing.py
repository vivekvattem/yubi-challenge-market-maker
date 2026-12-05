"""Research-only causal flow gate; frozen core pricing and exchange are reused."""
from collections import deque
from dataclasses import dataclass
from unittest.mock import patch

from yubi_mm.engine import Engine
from yubi_mm.strategy import quotes as base_quotes
from scripts.research_quote_sizing import tapered_quotes

@dataclass(frozen=True)
class GateConfig:
    window: int = 20
    minimum: int = 8
    imbalance: float = 0.65
    persistence: float = 0.80

    def __post_init__(self):
        if any(type(x) is not int for x in (self.window, self.minimum)) or not 1 <= self.minimum <= self.window:
            raise ValueError('invalid gate observation counts')
        if any(type(x) not in (int, float) for x in (self.imbalance, self.persistence)) or not 0 < self.imbalance <= 1 or not 0.5 < self.persistence <= 1:
            raise ValueError('invalid gate thresholds')

class FlowGate:
    def __init__(self, config=None):
        self.config = config or GateConfig()
        self.flow = deque(maxlen=self.config.window)

    def observe(self, side, quantity):
        if type(side) is not int or side not in (-1, 1) or type(quantity) is not int or quantity <= 0:
            raise ValueError('invalid signed trade volume')
        self.flow.append(side * quantity)

    def direction(self):
        if len(self.flow) < self.config.minimum:
            return 0
        total = sum(abs(x) for x in self.flow)
        signed = sum(self.flow)
        direction = (signed > 0) - (signed < 0)
        persistence = sum(x * direction > 0 for x in self.flow) / len(self.flow)
        if direction and abs(signed) / total >= self.config.imbalance and persistence >= self.config.persistence:
            return direction
        return 0

    def protects(self, side, position):
        return side * position > 0 and side * self.direction() < 0

class SizingEngine(Engine):
    """Sequential research harness, no scenario identifier or future label input.

    Global quote substitution is scoped to one synchronous _decide call. This
    mirrors the predecessor research harness and is not safe for threaded runs.
    Existing orders retain their quantity until normal fill/cancel/ack handling.
    """
    def __init__(self, sizing='fixed', config=None, gate_config=None):
        if sizing not in ('fixed', 'always', 'gated'):
            raise ValueError('unknown research policy')
        super().__init__('fixed', config)
        self.sizing = sizing
        self.gate = FlowGate(gate_config)
        self.gate_signal_decisions = 0
        self.proposed_quotes = 0
        self.inventory_increasing_quotes = 0
        self.protected_quotes = 0
        self.reduced_quotes = 0
        self.gate_trace = []

    def _external(self, event):
        super()._external(event)
        if event.kind == 'trade':
            self.gate.observe(event.side, event.qty)

    def _research_quotes(self, policy, state, config):
        baseline = base_quotes('fixed', state, config)
        direction = self.gate.direction()
        self.gate_trace.append((state.ts, direction))
        self.gate_signal_decisions += bool(direction)
        self.proposed_quotes += len(baseline)
        result = []
        tapered = {side: quantity for side, price, quantity in tapered_quotes('fixed', state, config)}
        for side, price, quantity in baseline:
            increasing = side * state.position > 0
            protect = self.sizing == 'always' and increasing or self.sizing == 'gated' and self.gate.protects(side, state.position)
            self.inventory_increasing_quotes += increasing
            self.protected_quotes += bool(protect)
            if protect:
                smaller = tapered.get(side, 0)
                self.reduced_quotes += smaller < quantity
                quantity = smaller
            if quantity:
                result.append((side, price, quantity))
        return result

    def _decide(self):
        with patch('yubi_mm.engine.quotes', self._research_quotes):
            super()._decide()

    def gate_metrics(self):
        n = len(self.decisions)
        return {'gate_signal_decisions': self.gate_signal_decisions,
                'gate_activation_rate': self.gate_signal_decisions / n if n else 0,
                'proposed_quotes': self.proposed_quotes,
                'inventory_increasing_quotes': self.inventory_increasing_quotes,
                'protected_quotes': self.protected_quotes,
                'reduced_quotes': self.reduced_quotes,
                'quote_taper_rate': self.reduced_quotes / self.proposed_quotes if self.proposed_quotes else 0,
                'eligible_protection_rate': self.protected_quotes / self.inventory_increasing_quotes if self.inventory_increasing_quotes else 0}
