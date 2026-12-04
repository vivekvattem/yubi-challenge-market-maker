"""Research-only exogenous feeds; labels remain outside the engine."""
import random
from dataclasses import replace
from yubi_mm.model import Config, Event, SCENARIOS
from yubi_mm.scenarios import generate

SCENARIOS_RESEARCH = (*SCENARIOS, 'randomized_sweep')

def profiles():
    base = Config()
    return {'default': base, 'higher_fees': replace(base, fee_bps=3),
            'slower_acks': replace(base, ack_latency=4, cancel_latency=6)}

def make_feed(seed, scenario, steps=300):
    if scenario != 'randomized_sweep':
        return generate(seed, scenario, steps), {}
    rng = random.Random(seed ^ 0x5A17F10)
    # Draw regime controls independently of policy, inventory, and gate settings.
    onset = rng.randint(30, 80)
    duration = rng.randint(35, 90)
    direction = rng.choice((-1, 1))
    events = []
    mid = 1000
    for i in range(steps):
        active = onset <= i < onset + duration
        mid += rng.choice((-1, 0, 0, 1))
        if active:
            mid += direction * rng.choice((0, 0, 1))
        side = direction if active else rng.choice((-1, 1))
        qty = rng.randint(10, 20) if active else rng.randint(1, 9)
        ts, seq = 5*i, 3*i
        events.extend([Event(ts, seq, 'book', bid=mid-2, ask=mid+2, source_ts=ts),
                       Event(ts+1, seq+1, 'trade', price=mid+side*rng.randint(2, 6), qty=qty, side=side),
                       Event(ts+4, seq+2, 'timer')])
    return events, {'onset_step': onset, 'duration_steps': duration, 'direction': direction,
                    'note': 'Evaluator-only labels; never passed to strategy or engine'}
