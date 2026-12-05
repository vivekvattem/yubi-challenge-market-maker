"""Run the research optimized engine; frozen package CLI remains unchanged."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'src'))
from scripts.optimized_engine import OptimizedEngine
from yubi_mm.adapter import read_jsonl
from yubi_mm.evaluation import metrics
from yubi_mm.model import Config, POLICIES, SCENARIOS
from yubi_mm.scenarios import generate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--policy', choices=POLICIES, default='toxicity')
    parser.add_argument('--scenario', choices=SCENARIOS, default='normal')
    parser.add_argument('--seed', type=int, default=1)
    parser.add_argument('--steps', type=int, default=300)
    parser.add_argument('--input', type=Path)
    parser.add_argument('--config', type=Path, default=ROOT / 'configs/default.json')
    parser.add_argument('--audit-interval', type=int, default=1024)
    args = parser.parse_args()
    config = Config(**json.loads(args.config.read_text()))
    feed = read_jsonl(args.input) if args.input else generate(args.seed, args.scenario, args.steps)
    engine = OptimizedEngine(args.policy, config, args.audit_interval).run(feed)
    print(json.dumps({'engine': 'optimized_research', 'audit_interval': engine.audit_interval,
                      'full_historical_audits': engine.full_audits,
                      'metrics': metrics(engine)}, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
