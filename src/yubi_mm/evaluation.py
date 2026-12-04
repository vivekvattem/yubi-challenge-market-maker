"""Offline evaluation only: future prices never enter the trading engine."""
import bisect
import cProfile
import csv
import hashlib
import io
import json
import math
import platform
import pstats
import statistics
import time
from dataclasses import asdict
from pathlib import Path

from .engine import Engine
from .model import Config, POLICIES, SCENARIOS
from .scenarios import generate
from .volatility import GJRParameters


def percentile(values, quantile):
    """Linear-interpolated sample percentile, in the units of values."""
    if not values:
        return 0.0
    ordered = sorted(values)
    index = (len(ordered) - 1) * quantile
    lower = math.floor(index)
    upper = math.ceil(index)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (index - lower)


def metrics(engine):
    """Report tick/lot units and signed, fee-exclusive markouts at horizons 5/20."""
    ledger = engine.ledger
    peak = 0
    drawdown = 0
    for _, value, _ in engine.equity:
        peak = max(peak, value)
        drawdown = max(drawdown, peak - value)
    times = [ts for ts, _ in engine.mid_history]
    markouts = {}
    side_results = {}
    for side, name in ((1, 'buy'), (-1, 'sell')):
        fills = [fill for fill in ledger.fills if fill.side == side]
        side_results[name] = {'fills': len(fills), 'filled_qty': sum(fill.qty for fill in fills)}
        for horizon in (5, 20):
            weighted = []
            censored_qty = 0
            for fill in fills:
                index = bisect.bisect_left(times, fill.ts + horizon)
                if index == len(times):
                    censored_qty += fill.qty
                else:
                    mid = engine.mid_history[index][1] / 2
                    weighted.append((fill.side * (mid - fill.price), fill.qty))
            quantity = sum(qty for _, qty in weighted)
            markouts[f'{name}_{horizon}'] = {
                'mean_ticks': sum(value * qty for value, qty in weighted) / quantity if quantity else None,
                'observed_qty': quantity,
                'censored_qty': censored_qty,
            }
    filled_qty = sum(fill.qty for fill in ledger.fills)
    processing_ns = sum(engine.event_ns)
    return {
        'net_pnl_ticks': engine.equity[-1][1] / 10000 if engine.equity else 0.0,
        'worst_drawdown_ticks': drawdown / 10000,
        'peak_inventory_lots': max((abs(position) for _, _, position in engine.equity), default=0),
        'final_inventory_lots': ledger.position,
        'risk_breaches': engine.breaches,
        'fills': len(ledger.fills),
        'filled_qty': filled_qty,
        'submitted_qty': engine.submitted_qty,
        'fill_rate': filled_qty / engine.submitted_qty if engine.submitted_qty else 0.0,
        'fees_ticks': ledger.fees / 10000,
        'suppressed_decisions': engine.suppressed,
        'decisions': len(engine.decisions),
        'markouts': markouts,
        'by_side': side_results,
        'processed_events': len(engine.event_ns),
        'latency_p50_ns': percentile(engine.event_ns, .50),
        'latency_p95_ns': percentile(engine.event_ns, .95),
        'latency_p99_ns': percentile(engine.event_ns, .99),
        'processing_events_per_second': len(engine.event_ns) * 1e9 / processing_ns if processing_ns else 0.0,
    }


def _source_digest():
    digest = hashlib.sha256()
    root = Path(__file__).parent
    for path in sorted(root.glob('*.py')):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def _metadata():
    return {
        'data': 'synthetic; no official venue feed or adapter contract supplied',
        'machine': platform.platform(),
        'processor': platform.processor(),
        'python': platform.python_version(),
        'source_sha256': _source_digest(),
        'gjr_parameters': asdict(GJRParameters()),
        'timing_scope': 'event heap pop, handlers, quote decisions, full invariant checks and equity recording; excludes input validation, initial heap loading, feature feed generation, evaluation and I/O',
        'units': 'prices/PnL/markouts in ticks; quantity in lots; timestamps/horizons in synthetic time units',
        'markout_convention': 'quantity-weighted side*(future_mid-fill_price), fee exclusive; first received accepted book snapshot at or after fill.ts+horizon; unavailable tail censored; gaps can extend effective horizon',
    }


def _paired(rows, seeds):
    """Paired seed means; Student-t 95% intervals for n=8, exploratory small sample."""
    indexed = {(r['scenario'], r['seed'], r['policy']): r for r in rows}
    results = []
    comparisons = [('toxicity', 'fixed'), ('toxicity', 'inventory')]
    if 'gjr_garch' in POLICIES:
        comparisons.extend(('gjr_garch', baseline) for baseline in ('fixed', 'inventory', 'toxicity'))
    for scenario in SCENARIOS:
        for policy, baseline in comparisons:
            for metric in ('net_pnl_ticks', 'worst_drawdown_ticks', 'filled_qty', 'fill_rate'):
                diffs = [indexed[(scenario, seed, policy)][metric] - indexed[(scenario, seed, baseline)][metric] for seed in seeds]
                mean = statistics.mean(diffs)
                # For other sample sizes report uncertainty descriptively, without an uncalibrated CI.
                half = 2.364624251 * statistics.stdev(diffs) / math.sqrt(8) if len(diffs) == 8 else None
                results.append({'scenario': scenario, 'comparison': f'{policy}-minus-{baseline}', 'metric': metric, 'n': len(diffs), 'mean_difference': mean,
                                'seed_differences': diffs,
                                'ci95_low': mean - half if half is not None else None,
                                'ci95_high': mean + half if half is not None else None,
                                'interval_method': 'paired Student-t df=7; exploratory; no multiplicity adjustment' if half is not None else 'not computed; eight seeds required'})
    return results


def evaluate(output_dir, seeds=range(100, 108), steps=300, config=None):
    """Write reproducible per-seed/side metrics and paired uncertainty artifacts."""
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    config = config or Config()
    seeds = list(seeds)
    if not seeds or len(set(seeds)) != len(seeds):
        raise ValueError('evaluation requires nonempty unique seeds')
    start = time.perf_counter()
    rows = []
    for scenario in SCENARIOS:
        for seed in seeds:
            feed = generate(seed, scenario, steps)
            for policy in POLICIES:
                engine = Engine(policy, config).run(feed)
                rows.append({'scenario': scenario, 'seed': seed, 'policy': policy, **metrics(engine)})
    paired = _paired(rows, seeds)
    summary = []
    for scenario in SCENARIOS:
        for policy in POLICIES:
            group = [row for row in rows if row['scenario'] == scenario and row['policy'] == policy]
            summary.append({'scenario': scenario, 'policy': policy, **{
                key: statistics.mean(row[key] for row in group)
                for key in ('net_pnl_ticks', 'worst_drawdown_ticks', 'peak_inventory_lots', 'fills', 'fill_rate', 'filled_qty', 'fees_ticks', 'suppressed_decisions', 'risk_breaches')
            }})
    report = {'metadata': _metadata(), 'config': asdict(config), 'config_sha256': hashlib.sha256(json.dumps(asdict(config), sort_keys=True).encode()).hexdigest(), 'seeds': seeds, 'steps': steps,
              'elapsed_seconds': time.perf_counter() - start, 'results': rows, 'summary': summary, 'paired_differences': paired}
    (destination / 'evaluation.json').write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    with (destination / 'summary.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(summary[0]))
        writer.writeheader()
        writer.writerows(summary)
    return report


def benchmark(output_dir, steps=300, config=None, policy='toxicity'):
    """Measure unprofiled 1x/10x workloads, then profile a separate 10x replay."""
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    config = config or Config()
    if policy not in POLICIES:
        raise ValueError('unknown benchmark policy')
    rows = []
    for scale in (1, 10):
        events = generate(701, 'informed', steps * scale)
        start = time.perf_counter()
        engine = Engine(policy, config).run(events)
        elapsed = time.perf_counter() - start
        rows.append({'scale': scale, 'external_events': len(events), 'elapsed_seconds': elapsed,
                     'end_to_end_events_per_second': len(events) / elapsed, **metrics(engine)})
    events = generate(701, 'informed', steps * 10)
    profiler = cProfile.Profile()
    profiler.runcall(Engine(policy, config).run, events)
    profiler.dump_stats(str(destination / 'profile_10x.prof'))
    stats = pstats.Stats(profiler)
    candidates = [(key, value) for key, value in stats.stats.items() if '/yubi_mm/' in key[0] and key[2] != 'run']
    key, value = max(candidates, key=lambda item: item[1][2])
    stream = io.StringIO()
    pstats.Stats(profiler, stream=stream).sort_stats('tottime').print_stats(25)
    (destination / 'profile_10x.txt').write_text(stream.getvalue())
    report = {'metadata': _metadata(), 'policy': policy, 'scenario': 'informed', 'seed': 701,
              'config': asdict(config), 'config_sha256': hashlib.sha256(json.dumps(asdict(config), sort_keys=True).encode()).hexdigest(), 'workloads': rows,
              'profile_scope': 'separate 10x replay with cProfile; not used for latency quantiles',
              'bottleneck': {'file': Path(key[0]).name, 'line': key[1], 'function': key[2], 'self_seconds': value[2], 'cumulative_seconds': value[3]},
              'remediation': 'Maintain active-order indexes and running cash/position reconciliation totals; retain full historical reconciliation in tests or periodic audit. Re-measure before changing implementation.'}
    (destination / 'benchmark.json').write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    return report
