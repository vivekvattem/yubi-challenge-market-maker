"""One-pass, protocol-driven synthetic sizing experiment (standard library only).

Run from any directory: python3 scripts/research_regime_sizing.py --split development.
Final test refuses an unfrozen or uncommitted protocol. No tuning/search interface.
"""
import argparse
import csv
import hashlib
import json
import math
import os
import platform
import statistics
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'src'))
from scripts.regime_sizing import GateConfig, SizingEngine
from scripts.regime_scenarios import make_feed, profiles, SCENARIOS_RESEARCH
from yubi_mm.evaluation import metrics

PROTOCOL = ROOT / 'configs/research/regime_sizing_protocol.json'
POLICIES = ('fixed', 'always', 'gated')
COMPARISONS = (('gated', 'always'), ('gated', 'fixed'), ('always', 'fixed'))
METRICS = ('net_pnl_ticks', 'worst_drawdown_ticks', 'peak_inventory_lots', 'filled_qty', 'fees_ticks', 'fill_rate')
T95 = {1:12.706204736, 2:4.30265273, 3:3.182446305, 4:2.776445105, 5:2.570581836,
       6:2.446911851, 7:2.364624251, 8:2.306004135, 9:2.262157163, 10:2.228138852,
       11:2.20098516, 12:2.17881283, 13:2.160368656, 14:2.144786688, 15:2.131449546,
       16:2.119905299, 17:2.109815578, 18:2.10092204, 19:2.093024054, 20:2.085963447,
       21:2.079613845, 22:2.073873068, 23:2.06865761, 24:2.063898562, 25:2.059538553,
       26:2.055529439, 27:2.051830516, 28:2.048407142, 29:2.045229642, 30:2.042272456,
       31:2.039513446}


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def sha256(value):
    return hashlib.sha256(value).hexdigest()


def file_hashes(paths):
    hashes = {str(path.relative_to(ROOT)): sha256(path.read_bytes()) for path in sorted(paths)}
    return {'sha256': sha256(canonical(hashes)), 'files': hashes}


def git(*args):
    result = subprocess.run(['git', *args], cwd=ROOT, capture_output=True)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors='replace'))
    return result.stdout


def interval(values):
    values = list(values)
    n = len(values)
    mean = statistics.mean(values) if n else None
    half = T95[n-1] * statistics.stdev(values) / math.sqrt(n) if 2 <= n <= 32 else None
    return {'n': n, 'mean_difference': mean,
            'ci95_low': mean - half if half is not None else None,
            'ci95_high': mean + half if half is not None else None,
            'wins': sum(x > 0 for x in values), 'losses': sum(x < 0 for x in values),
            'ties': sum(x == 0 for x in values),
            'interval_method': f'paired Student-t df={n-1}; exploratory, no multiplicity adjustment' if half is not None else 'insufficient observations'}


def paired_cells(rows, protocol, seeds):
    lookup = {(r['profile'], r['scenario'], r['seed'], r['policy']): r for r in rows}
    result = []
    for profile in protocol['profiles']:
        for scenario in protocol['scenarios']:
            for newer, older in COMPARISONS:
                for metric in (*METRICS, 'markout_buy_5', 'markout_buy_20', 'markout_sell_5', 'markout_sell_20'):
                    values = []
                    for seed in seeds:
                        new = lookup[profile, scenario, seed, newer]
                        old = lookup[profile, scenario, seed, older]
                        if metric.startswith('markout_'):
                            name = metric.removeprefix('markout_')
                            a, b = new['markouts'][name]['mean_ticks'], old['markouts'][name]['mean_ticks']
                        else:
                            a, b = new[metric], old[metric]
                        if a is not None and b is not None:
                            values.append((seed, a-b))
                    result.append({'profile': profile, 'scenario': scenario,
                                   'comparison': f'{newer}-minus-{older}', 'metric': metric,
                                   **interval(value for _, value in values),
                                   'seed_differences': dict(values)})
    return result


def seed_blocks(rows, protocol, seeds):
    lookup = {(r['profile'], r['scenario'], r['seed'], r['policy']): r for r in rows}
    cells = [(p, s) for p in protocol['profiles'] for s in protocol['scenarios']]
    groups = {'overall': cells,
              'non_sweep': [(p,s) for p,s in cells if s not in ('sweep', 'randomized_sweep')]}
    groups.update({f'profile:{p}': [(a,s) for a,s in cells if a == p] for p in protocol['profiles']})
    groups.update({f'leave_out:{s}': [(p,a) for p,a in cells if a != s] for s in protocol['scenarios']})
    result = []
    for label, selected in groups.items():
        for newer, older in COMPARISONS:
            values = {seed: statistics.mean(lookup[p,s,seed,newer]['net_pnl_ticks'] - lookup[p,s,seed,older]['net_pnl_ticks'] for p,s in selected) for seed in seeds}
            result.append({'group': label, 'comparison': f'{newer}-minus-{older}',
                           'metric': 'net_pnl_ticks', 'scenario_profile_cells_per_seed': len(selected),
                           **interval(values.values()), 'seed_differences': values})
    return result


def summaries(rows, protocol):
    result = []
    for profile in protocol['profiles']:
        for scenario in protocol['scenarios']:
            for policy in POLICIES:
                selected = [r for r in rows if (r['profile'],r['scenario'],r['policy']) == (profile,scenario,policy)]
                row = {'profile': profile, 'scenario': scenario, 'policy': policy, 'n': len(selected)}
                for metric in (*METRICS, 'fills', 'submitted_qty', 'risk_breaches', 'gate_activation_rate', 'quote_taper_rate', 'eligible_protection_rate', 'gate_signal_decisions', 'protected_quotes', 'reduced_quotes'):
                    row[metric] = statistics.mean(r[metric] for r in selected)
                for side in ('buy', 'sell'):
                    row[f'{side}_filled_qty'] = statistics.mean(r['by_side'][side]['filled_qty'] for r in selected)
                    for horizon in (5,20):
                        key = f'{side}_{horizon}'
                        observed = sum(r['markouts'][key]['observed_qty'] for r in selected)
                        total = sum((r['markouts'][key]['mean_ticks'] or 0) * r['markouts'][key]['observed_qty'] for r in selected)
                        row[f'markout_{key}_pooled_ticks'] = total / observed if observed else None
                        row[f'markout_{key}_observed_qty'] = observed
                        row[f'markout_{key}_censored_qty'] = sum(r['markouts'][key]['censored_qty'] for r in selected)
                result.append(row)
    return result


def criteria(blocks, summary, rows, test_result, split):
    indexed = {(r['group'],r['comparison']):r for r in blocks}
    cells = {(r['profile'],r['scenario'],r['policy']):r for r in summary}
    checks = {}
    for label, comparison in (('beats_always','gated-minus-always'),('beats_fixed','gated-minus-fixed')):
        value = indexed['overall',comparison]
        checks[label] = {'passed': value['ci95_low'] is not None and value['ci95_low'] > 0 and value['wins'] >= 20,
                         'ci95_low':value['ci95_low'], 'positive_seed_blocks':value['wins'], 'required_positive_seed_blocks':20}
    non = indexed['non_sweep','gated-minus-fixed']
    loo = {label.removeprefix('leave_out:'): r['mean_difference'] for (label,comparison),r in indexed.items() if label.startswith('leave_out:') and comparison == 'gated-minus-fixed'}
    checks['not_single_scenario'] = {'passed':non['ci95_low'] is not None and non['ci95_low'] > 0 and all(x > 0 for x in loo.values()),
                                     'non_sweep_ci95_low':non['ci95_low'], 'leave_one_scenario_out_means':loo}
    retention = []
    for profile in sorted({r['profile'] for r in summary}):
        for scenario in ('sweep','randomized_sweep'):
            fixed = cells[profile,scenario,'fixed']['worst_drawdown_ticks']
            always = cells[profile,scenario,'always']['worst_drawdown_ticks']
            gated = cells[profile,scenario,'gated']['worst_drawdown_ticks']
            denominator, numerator = fixed-always, fixed-gated
            ratio = numerator/denominator if denominator > 0 else None
            retention.append({'profile':profile,'scenario':scenario,'fixed_mean_dd':fixed,'always_mean_dd':always,'gated_mean_dd':gated,
                              'baseline_protection_denominator':denominator,'gated_protection_numerator':numerator,'retention_ratio':ratio,
                              'passed':denominator > 0 and numerator > 0 and ratio >= .25})
    checks['drawdown_protection'] = {'passed':all(x['passed'] for x in retention),'cells':retention}
    breaches = sum(r['risk_breaches'] for r in rows)
    checks['safety'] = {'passed':breaches == 0 and test_result['passed'], 'risk_breaches':breaches,'tests_passed':test_result['passed']}
    eligible = split == 'test'
    passed = eligible and all(x['passed'] for x in checks.values())
    return {'assessed_for_selection':eligible,'all_criteria_passed':passed,'checks':checks,
            'decision':'candidate for further synthetic validation; no live-edge claim' if passed else 'retain fixed baseline; gated sizing remains experimental',
            'development_note':'Development diagnostics only; 20-of-32 criterion is not applicable until final split.' if not eligible else None}


def write_csv(path, rows):
    with path.open('w', newline='') as stream:
        writer = csv.DictWriter(stream,fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v,sort_keys=True) if isinstance(v,(dict,list)) else v for k,v in row.items()})


def run(split, output=None):
    protocol_bytes = PROTOCOL.read_bytes()
    protocol = json.loads(protocol_bytes)
    if tuple(protocol['scenarios']) != tuple(SCENARIOS_RESEARCH) or tuple(protocol['policies']) != POLICIES:
        raise ValueError('protocol and implementation scenarios/policies disagree')
    expected_comparisons = tuple(f'{a}-minus-{b}' for a,b in COMPARISONS)
    if tuple(protocol['comparisons']) != expected_comparisons:
        raise ValueError('protocol comparison list disagrees')
    if split == 'test':
        if protocol['status'] != 'frozen':
            raise ValueError('final test requires frozen protocol')
        if git('show','HEAD:configs/research/regime_sizing_protocol.json') != protocol_bytes:
            raise ValueError('final test protocol must match committed HEAD bytes')
    seeds = protocol[f'{split}_seeds']
    if len(seeds) != (12 if split == 'development' else 32) or len(set(seeds)) != len(seeds):
        raise ValueError('protocol requires 12 distinct development or32 distinct test seeds')
    if set(protocol['development_seeds']) & set(protocol['test_seeds']):
        raise ValueError('development/test seed overlap')
    gate = GateConfig(**protocol['gate'])
    configured_profiles = profiles()
    if set(configured_profiles) != set(protocol['profiles']):
        raise ValueError('profile names disagree')
    for name, fields in protocol['profiles'].items():
        actual = asdict(configured_profiles[name])
        if any(actual[k] != v for k,v in fields.items()):
            raise ValueError('protocol profile parameters disagree')
    destination = Path(output) if output else ROOT/'research_artifacts/regime-aware-sizing'/split
    destination.mkdir(parents=True,exist_ok=True)
    if (destination/'results.json').exists() or (destination/'run_started.json').exists():
        raise FileExistsError('one-pass output exists; preserve it, do not silently rerun or tune')
    start = time.perf_counter()
    algorithm = file_hashes([ROOT/'scripts'/name for name in ('regime_sizing.py','regime_scenarios.py','research_quote_sizing.py','research_regime_sizing.py')])
    core = file_hashes(list((ROOT/'src/yubi_mm').glob('*.py')))
    parameters = {'gate':asdict(gate),'profiles':{key:asdict(value) for key,value in configured_profiles.items()},'steps':protocol['steps']}
    metadata = {'split':split,'protocol_status':protocol['status'],'git_head':git('rev-parse','HEAD').decode().strip(),
                'protocol_sha256':sha256(protocol_bytes),'algorithm':algorithm,'core':core,'parameters':parameters,
                'parameter_sha256':sha256(canonical(parameters)),'seeds':seeds,
                'machine':platform.platform(),'processor':platform.processor(),'cpu_count':os.cpu_count(),'python':platform.python_version(),
                'uncertainty_unit':'independent seed block; equal weight across included scenario/profile cells; profiles are not independent replicates',
                'markouts':'quantity-weighted side*(first received accepted mid at/after fill time+horizon-fill price), fee exclusive; unavailable tails censored',
                'timing_scope':'wall time includes core/targeted tests, sequential replay, metrics and aggregation; excludes result serialization',
                'numeric_policy':'strict >0 win and <0 loss; no statistical or economic deadband',
                'selection_criteria':protocol['candidate_criteria']}
    (destination/'run_started.json').write_text(json.dumps(metadata,indent=2)+'\n')
    env = dict(os.environ)
    env['PYTHONPATH'] = str(ROOT/'src')+os.pathsep+str(ROOT)
    test = subprocess.run([sys.executable,'-m','unittest','discover','-s','tests','-v'],cwd=ROOT,env=env,capture_output=True,text=True)
    test_output = test.stdout + test.stderr
    (destination/'tests.txt').write_text(test_output)
    test_result = {'passed':test.returncode == 0 and 'test_regime_sizing' in test_output,
                   'exit_code':test.returncode,'targeted_tests_observed':'test_regime_sizing' in test_output,
                   'output_sha256':sha256(test_output.encode()),'command':f'{sys.executable} -m unittest discover -s tests -v'}
    rows = []
    feed_labels = []
    for scenario in protocol['scenarios']:
        for seed in seeds:
            events, labels = make_feed(seed,scenario,protocol['steps'])
            immutable_feed = tuple(events)
            digest = sha256(canonical([asdict(event) for event in immutable_feed]))
            feed_labels.append({'scenario':scenario,'seed':seed,'feed_sha256':digest,'offline_labels':labels})
            for name, config in configured_profiles.items():
                for policy in POLICIES:
                    engine = SizingEngine(policy,config,gate).run(immutable_feed)
                    if sha256(canonical([asdict(event) for event in immutable_feed])) != digest:
                        raise AssertionError('policy mutated common feed')
                    rows.append({'profile':name,'scenario':scenario,'seed':seed,'policy':policy,'feed_sha256':digest,
                                 **metrics(engine),**engine.gate_metrics()})
        print(f'{split}: {scenario} complete ({len(rows)} runs)',flush=True)
    cells = paired_cells(rows,protocol,seeds)
    blocks = seed_blocks(rows,protocol,seeds)
    summary = summaries(rows,protocol)
    selection = criteria(blocks,summary,rows,test_result,split)
    if PROTOCOL.read_bytes() != protocol_bytes or file_hashes(list((ROOT/'src/yubi_mm').glob('*.py'))) != core or file_hashes([ROOT/'scripts'/name for name in ('regime_sizing.py','regime_scenarios.py','research_quote_sizing.py','research_regime_sizing.py')]) != algorithm:
        raise RuntimeError('protocol/core/algorithm changed while experiment was running; results invalid')
    metadata['duration_seconds'] = time.perf_counter()-start
    raw = {'metadata':metadata,'offline_feed_labels':feed_labels,'runs':rows}
    report = {'metadata':metadata,'tests':test_result,'run_count':len(rows),'per_cell_comparisons':cells,
              'seed_block_comparisons':blocks,'policy_summaries':summary,'selection':selection}
    (destination/'raw.json').write_text(json.dumps(raw,indent=2,allow_nan=False)+'\n')
    (destination/'results.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    write_csv(destination/'summary.csv',summary)
    write_csv(destination/'paired_cells.csv',cells)
    write_csv(destination/'seed_blocks.csv',blocks)
    print(json.dumps({'split':split,'run_count':len(rows),'duration_seconds':metadata['duration_seconds'],'selection':selection},indent=2))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--split',choices=('development','test'),required=True)
    parser.add_argument('--output',type=Path)
    args = parser.parse_args()
    run(args.split,args.output)


if __name__ == '__main__':
    main()
