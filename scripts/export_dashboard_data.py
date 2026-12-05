"""Export deterministic, recorded Python replays for the static dashboard."""
import argparse
import hashlib
import json
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/'src'))
from yubi_mm.engine import Engine
from yubi_mm.evaluation import metrics, _source_digest
from yubi_mm.model import Config, POLICIES, SCENARIOS
from yubi_mm.scenarios import generate

POLICY_LABELS = {'fixed':'Fixed spread','inventory':'Inventory skew',
                 'toxicity':'Flow + rolling volatility','gjr_garch':'Flow + GJR-GARCH (experimental)'}
SCENARIO_LABELS = {'normal':'Normal flow','informed':'Informed flow + jumps','sweep':'One-sided sweeps',
                   'wide':'Wide spread','stale':'Stale updates','race':'Cancel/fill races'}
TIMING_FIELDS = {'latency_p50_ns','latency_p95_ns','latency_p99_ns','processing_events_per_second'}


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()


def no_timing(engine):
    return {key:value for key,value in metrics(engine).items() if key not in TIMING_FIELDS}


def source_commit():
    """Git is optional in source archives/containers; never invent a commit ID."""
    try:
        return subprocess.run(['git','rev-parse','HEAD'],cwd=ROOT,capture_output=True,
                              text=True,check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


class TraceEngine(Engine):
    """Observe the core's external-decision boundary without changing its behavior."""
    def __init__(self, policy, config):
        super().__init__(policy,config)
        self.frames=[]
        self.events=[]
        self._current_event=None
        self._fill_start=0
        self._filled_lots=0

    def _external(self,event):
        self._current_event=event
        self._fill_start=len(self.ledger.fills)
        super()._external(event)

    def _decide(self):
        super()._decide()
        event=self._current_event
        new=self.ledger.fills[self._fill_start:]
        self._filled_lots += sum(fill.qty for fill in new)
        fresh=self.now-self.book_ts <= self.config.stale_after
        self.events.append({'t':event.ts,'kind':event.kind,'bid':self.bid,'ask':self.ask,
                            'trade':{'side':event.side,'price':event.price,'qty':event.qty} if event.kind=='trade' else None,
                            'fresh':fresh})
        self.frames.append({'pos':self.ledger.position,'cashTicks':self.ledger.cash/10000,
                            'pnl':(self.ledger.cash+self.ledger.position*(self.bid+self.ask)*5000)/10000,
                            'feesTicks':self.ledger.fees/10000,'fillCount':len(self.ledger.fills),
                            'filledLots':self._filled_lots,'quotes':[list(quote) for quote in self.decisions[-1][1]],
                            'orders':[[order.oid,order.side,order.price,order.remaining,order.status,order.canceling]
                                      for order in self.orders.values() if order.status in ('pending','live')],
                            'newFills':[[fill.side,fill.price,fill.qty,fill.fee/10000] for fill in new],
                            'buyExposure':self.exposure(1),'sellExposure':self.exposure(-1)})


def validate_oracle(trace,oracle):
    """Fail export if observation changes any decision, fill, ledger or equity path."""
    for name in ('decisions','orders','equity','mid_history','submitted_qty','suppressed','breaches'):
        if getattr(trace,name) != getattr(oracle,name):
            raise AssertionError(f'trace changed core {name}')
    if trace.ledger != oracle.ledger or no_timing(trace) != no_timing(oracle):
        raise AssertionError('trace changed core ledger or economic metrics')
    if len(trace.frames) != len(trace.decisions):
        raise AssertionError('one snapshot required for each external decision')


def export(output,seed=701,steps=180):
    if type(seed) is not int or type(steps) is not int or steps<=0:
        raise ValueError('integer seed and positive integer steps required')
    destination=Path(output)
    destination.mkdir(parents=True,exist_ok=True)
    config=Config()
    core_hash=_source_digest()
    exporter_hash=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    commit=source_commit()
    evaluation_path=ROOT/'artifacts/heldout/evaluation.json'
    evaluation_bytes=evaluation_path.read_bytes()
    evaluation=json.loads(evaluation_bytes)
    manifest={'schema':1,'sourceCommit':commit,'sourceSha256':core_hash,
              'exporterSha256':exporter_hash,'seed':seed,'steps':steps,
              'units':{'price':'ticks','quantity':'lots','time':'synthetic units'},'config':asdict(config),
              'policies':[{'id':policy,'label':POLICY_LABELS[policy]} for policy in POLICIES],
              'scenarios':[],
              'evaluation':{'seeds':evaluation['seeds'],'steps':evaluation['steps'],
                            'summary':evaluation['summary'],
                            'paired':[row for row in evaluation['paired_differences'] if row['metric']=='net_pnl_ticks'],
                            'sourceSha256':evaluation['metadata']['source_sha256'],
                            'artifactSha256':hashlib.sha256(evaluation_bytes).hexdigest()},
              'recording':{'boundary':'after every external-event quote decision; internal acknowledgments/cancels appear at the next external snapshot',
                           'quotes':'desired strategy quotes, not guaranteed accepted or resting',
                           'orders':'outstanding pending/live orders only, including canceling exposure',
                           'parity':'all24 scenario-policy traces compared exactly against untouched core Engine decisions, fills, orders, equity and economic metrics'}}
    for scenario in SCENARIOS:
        feed=tuple(generate(seed,scenario,steps))
        feed_hash=hashlib.sha256(canonical([asdict(event) for event in feed])).hexdigest()
        payload={'id':scenario,'seed':seed,'steps':steps,'events':None,'strategies':{},'feedSha256':feed_hash}
        for policy in POLICIES:
            trace=TraceEngine(policy,config).run(feed)
            oracle=Engine(policy,config).run(feed)
            validate_oracle(trace,oracle)
            if payload['events'] is None:
                payload['events']=trace.events
            elif payload['events'] != trace.events:
                raise AssertionError('strategies did not receive identical market clock/book/trades')
            payload['strategies'][policy]={'final':no_timing(trace),'frames':trace.frames}
        if hashlib.sha256(canonical([asdict(event) for event in feed])).hexdigest() != feed_hash:
            raise AssertionError('strategy mutated immutable common feed')
        encoded=canonical(payload)+b'\n'
        (destination/f'{scenario}.json').write_bytes(encoded)
        manifest['scenarios'].append({'id':scenario,'label':SCENARIO_LABELS[scenario],
                                      'file':f'{scenario}.json','frames':len(payload['events']),
                                      'sha256':hashlib.sha256(encoded).hexdigest()})
    if _source_digest()!=core_hash or hashlib.sha256(Path(__file__).read_bytes()).hexdigest()!=exporter_hash:
        raise RuntimeError('source changed during export')
    (destination/'manifest.json').write_bytes(canonical(manifest)+b'\n')
    return manifest


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT/'dashboard/data')
    parser.add_argument('--seed',type=int,default=701)
    parser.add_argument('--steps',type=int,default=180)
    args=parser.parse_args()
    result=export(args.output,args.seed,args.steps)
    print(f'Exported {len(result["scenarios"])} scenarios × {len(result["policies"])} policies; {3*args.steps} frames each.')


if __name__=='__main__':
    main()
