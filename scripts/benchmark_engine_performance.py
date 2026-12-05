"""Repeated, paired replay benchmark; the frozen core remains the behavior oracle."""
import argparse
import cProfile
import csv
import hashlib
import io
import json
import os
import platform
import pstats
import statistics
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/'src'))
from scripts.optimized_engine import OptimizedEngine
from yubi_mm.engine import Engine
from yubi_mm.evaluation import metrics
from yubi_mm.model import Config
from yubi_mm.scenarios import generate

TIMING_METRICS = {'latency_p50_ns','latency_p95_ns','latency_p99_ns','processing_events_per_second'}


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def sources():
    paths = sorted((ROOT/'src/yubi_mm').glob('*.py')) + [ROOT/'scripts/optimized_engine.py',Path(__file__).resolve()]
    files = {str(path.relative_to(ROOT)):hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}
    return {'sha256':digest(files),'files':files}


def snapshot(engine):
    """Exact comparisons include quantities, order queue/status and full equity path."""
    economic = {key:value for key,value in metrics(engine).items() if key not in TIMING_METRICS}
    return {'decisions':engine.decisions,'fills':[asdict(fill) for fill in engine.ledger.fills],
            'orders':{oid:asdict(order) for oid,order in engine.orders.items()},
            'cash':engine.ledger.cash,'position':engine.ledger.position,'fees':engine.ledger.fees,
            'fill_identifiers':sorted(engine.ledger.seen),'equity':engine.equity,
            'mid_history':engine.mid_history,'economic_metrics':economic,
            'book':(engine.now,engine.bid,engine.ask,engine.book_ts),
            'features':(list(engine.mids),list(engine.flow))}


def measure(engine, feed):
    start = time.perf_counter_ns()
    engine.run(feed)
    elapsed = (time.perf_counter_ns()-start)/1e9
    report = metrics(engine)
    return {'elapsed_seconds':elapsed,'external_events':len(feed),
            'external_events_per_second':len(feed)/elapsed,
            'all_events_wall_per_second':report['processed_events']/elapsed,
            'full_historical_audits':getattr(engine,'full_audits',report['processed_events']),
            'completion_audit_in_wall':isinstance(engine,OptimizedEngine),
            **report}


def dispersion(values):
    values = list(values)
    return {'n':len(values),'min':min(values),'median':statistics.median(values),
            'max':max(values),'mean':statistics.mean(values),
            'sample_stdev':statistics.stdev(values) if len(values)>1 else None}


def profile_optimized(destination, config, audit_interval):
    feed = tuple(generate(701,'informed',3000))
    engine = OptimizedEngine('toxicity',config,audit_interval=audit_interval)
    profiler = cProfile.Profile()
    profiler.runcall(engine.run,feed)
    profiler.dump_stats(str(destination/'optimized_10x.prof'))
    stats = pstats.Stats(profiler)
    own = [(key,value) for key,value in stats.stats.items() if '/yubi_mm/' in key[0] or key[0].endswith('/scripts/optimized_engine.py')]
    key,value = max(own,key=lambda item:item[1][2])
    stream = io.StringIO()
    pstats.Stats(profiler,stream=stream).sort_stats('tottime').print_stats(40)
    (destination/'optimized_10x_profile.txt').write_text(stream.getvalue())
    return {'scope':'separate optimized10x replay including periodic and completion audits; excluded from all unprofiled timing summaries',
            'largest_project_function_self_time':{'file':str(Path(key[0]).relative_to(ROOT)),'line':key[1],
                                                  'function':key[2],'primitive_calls':value[0],'total_calls':value[1],
                                                  'self_seconds':value[2],'cumulative_seconds':value[3]},
            'full_historical_audits':engine.full_audits,'fill_sha256':digest([asdict(fill) for fill in engine.ledger.fills])}


def run(output, runs=3, include_100x=False, audit_interval=1024):
    if type(runs) is not int or runs<=0:
        raise ValueError('positive repeats required')
    if type(audit_interval) is not int or audit_interval<=0:
        raise ValueError('positive audit interval required')
    destination = Path(output)
    destination.mkdir(parents=True,exist_ok=True)
    if (destination/'raw.json').exists():
        raise FileExistsError('preserve existing benchmark evidence; select a fresh --output directory')
    config = Config()
    fingerprint = sources()
    head = subprocess.run(['git','rev-parse','HEAD'],cwd=ROOT,capture_output=True,text=True,check=True).stdout.strip()
    metadata = {'git_head':head,'source':fingerprint,'config':asdict(config),'config_sha256':digest(asdict(config)),
                'machine':platform.platform(),'processor':platform.processor(),'cpu_count':os.cpu_count(),
                'python':platform.python_version(),'python_implementation':platform.python_implementation(),
                'timer':'time.perf_counter_ns','timer_resolution_seconds':time.get_clock_info('perf_counter').resolution,
                'policy':'toxicity','scenario':'informed','seed':701,'repeats':runs,'audit_interval':audit_interval,
                'wall_scope':'engine.run including validation, initial heap loading, replay, event checks, and optimized completion full-history audit; excludes construction, feed generation/hash, snapshot comparison, metrics evaluation, profiling and artifact I/O',
                'event_latency_scope':'heap pop, handler, decisions, event invariant check, equity recording; optimized periodic full-history audits included; completion full-history audit excluded from event_ns but included in wall time',
                'order':'within each workload: baseline/optimized for even-index repeats, optimized/baseline for odd-index repeats; no concurrent replays',
                'latency_summary':'medians across individual-run latency quantiles; not a pooled percentile',
                'limitations':'three repeats by default on a shared host; timing dispersion is descriptive, no speedup confidence interval or cross-machine generalization',
                'garbage_collection':'Python default enabled; no warmup replay or GC suppression',
                'data':'synthetic local feed; no venue compatibility or trading profitability claim'}
    start_all = time.perf_counter()
    rows,pairs = [],[]
    for scale in (1,10):
        feed = tuple(generate(701,'informed',300*scale))
        feed_sha = digest([asdict(event) for event in feed])
        for repeat in range(runs):
            order = ('baseline','optimized') if repeat%2==0 else ('optimized','baseline')
            states, reports = {},{}
            for name in order:
                engine = Engine('toxicity',config) if name=='baseline' else OptimizedEngine('toxicity',config,audit_interval=audit_interval)
                report = measure(engine,feed)
                state = snapshot(engine)
                reports[name] = report
                states[name] = state
                row = {'scale':scale,'repeat':repeat+1,'engine':name,'execution_order':list(order),
                       'feed_sha256':feed_sha,'component_sha256':{key:digest(value) for key,value in state.items()},
                       'ledger_fills_sha256':digest(state['fills']),**report}
                rows.append(row)
            matches = {key:states['baseline'][key]==states['optimized'][key] for key in states['baseline']}
            if not all(matches.values()):
                (destination/'parity_failure.json').write_text(json.dumps({'scale':scale,'repeat':repeat+1,'matches':matches},indent=2)+'\n')
                raise AssertionError(f'behavior parity failed: {matches}')
            if digest([asdict(event) for event in feed]) != feed_sha:
                raise AssertionError('replay mutated immutable common feed')
            pair = {'scale':scale,'repeat':repeat+1,'execution_order':list(order),'feed_sha256':feed_sha,
                    'exact_matches':matches,'all_behavior_equal':True,
                    'speedup':reports['baseline']['elapsed_seconds']/reports['optimized']['elapsed_seconds'],
                    'baseline_seconds':reports['baseline']['elapsed_seconds'],
                    'optimized_seconds':reports['optimized']['elapsed_seconds']}
            pairs.append(pair)
            print(f'{scale}x repeat{repeat+1}/{runs}: exact parity; baseline={pair["baseline_seconds"]:.6f}s optimized={pair["optimized_seconds"]:.6f}s speedup={pair["speedup"]:.3f}x',flush=True)
    summary=[]
    speedups=[]
    for scale in (1,10):
        by_engine = {}
        for name in ('baseline','optimized'):
            selected=[row for row in rows if row['scale']==scale and row['engine']==name]
            by_engine[name] = statistics.median(row['elapsed_seconds'] for row in selected)
            summary.append({'scale':scale,'engine':name,'repeats':runs,
                            **{f'wall_seconds_{key}':value for key,value in dispersion(row['elapsed_seconds'] for row in selected).items() if key!='n'},
                            'external_events':selected[0]['external_events'],'processed_events':selected[0]['processed_events'],
                            'external_events_per_second_median':statistics.median(row['external_events_per_second'] for row in selected),
                            'all_events_wall_per_second_median':statistics.median(row['all_events_wall_per_second'] for row in selected),
                            'latency_p50_ns_median':statistics.median(row['latency_p50_ns'] for row in selected),
                            'latency_p95_ns_median':statistics.median(row['latency_p95_ns'] for row in selected),
                            'latency_p99_ns_median':statistics.median(row['latency_p99_ns'] for row in selected),
                            'full_historical_audits':selected[0]['full_historical_audits']})
        speedups.append({'scale':scale,'ratio_of_median_wall_times':by_engine['baseline']/by_engine['optimized'],
                         'paired_speedup':dispersion(pair['speedup'] for pair in pairs if pair['scale']==scale)})
    profile = profile_optimized(destination,config,audit_interval)
    scaling = None
    if include_100x:
        feed = tuple(generate(701,'informed',30000))
        engine = OptimizedEngine('toxicity',config,audit_interval=audit_interval)
        scaling = {'scale':100,'engine':'optimized','feed_sha256':digest([asdict(event) for event in feed]),
                   **measure(engine,feed),'ledger_fills_sha256':digest([asdict(fill) for fill in engine.ledger.fills]),
                   'parity_scope':'optimized-only scale experiment; no100x oracle replay or parity claim'}
        print(f'100x optimized-only: {scaling["elapsed_seconds"]:.6f}s; final full-history audit passed',flush=True)
    if sources()!=fingerprint:
        raise RuntimeError('source changed while benchmarking; evidence invalid')
    metadata['total_duration_seconds']=time.perf_counter()-start_all
    raw={'metadata':metadata,'runs':rows,'paired_comparisons':pairs,'optimized_only_100x':scaling}
    result={'metadata':metadata,'summary':summary,'speedups':speedups,'optimized_profile':profile,
            'all_pairs_exact_behavior_equal':all(pair['all_behavior_equal'] for pair in pairs),'optimized_only_100x':scaling}
    (destination/'raw.json').write_text(json.dumps(raw,indent=2,allow_nan=False)+'\n')
    (destination/'results.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    with (destination/'summary.csv').open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(summary[0]))
        writer.writeheader()
        writer.writerows(summary)
    print(json.dumps({'speedups':speedups,'optimized_profile':profile,'total_duration_seconds':metadata['total_duration_seconds']},indent=2))
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT/'research_artifacts/engine-performance')
    parser.add_argument('--runs',type=int,default=3)
    parser.add_argument('--audit-interval',type=int,default=1024)
    parser.add_argument('--include-100x',action='store_true')
    args=parser.parse_args()
    run(args.output,args.runs,args.include_100x,args.audit_interval)


if __name__=='__main__':
    main()
