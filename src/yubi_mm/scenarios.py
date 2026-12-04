import random
from .model import Event, SCENARIOS

def generate(seed=1, scenario='normal', steps=300):
    if scenario not in SCENARIOS or type(steps) is not int or steps <= 0:
        raise ValueError('unknown scenario or invalid steps')
    rng = random.Random(seed)
    events = []
    mid = 1000
    seq = 0
    for i in range(steps):
        ts = i * 5
        jump = scenario == 'informed' and i % 40 in (35, 36, 37)
        direction = 1 if (i // 40) % 2 == 0 else -1
        mid += direction * 4 if jump else rng.choice((-1, 0, 0, 1))
        spread = 8 if scenario == 'wide' else 2
        # Delayed source stamps expose stale snapshots; no future jump labels in events.
        source = max(0, ts - 25) if scenario == 'stale' and i % 60 >= 30 else ts
        events.append(Event(ts, seq, 'book', bid=mid-spread, ask=mid+spread, source_ts=source)); seq += 1
        side = direction if scenario == 'informed' and i % 40 >= 30 else (1 if scenario == 'sweep' and i % 70 < 55 else rng.choice((-1, 1)))
        qty = rng.randint(1, 9) if scenario != 'sweep' else 15
        price = mid + side * rng.randint(spread, spread + 4)
        events.append(Event(ts + (3 if scenario == 'race' else 1), seq, 'trade', price=price, qty=qty, side=side)); seq += 1
        events.append(Event(ts+4, seq, 'timer')); seq += 1
    return events
