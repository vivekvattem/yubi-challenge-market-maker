import argparse
import json
from pathlib import Path
from .adapter import read_jsonl
from .engine import Engine
from .model import Config, POLICIES, SCENARIOS
from .scenarios import generate

def main():
    parser = argparse.ArgumentParser(description='Synthetic market-making laboratory; no live venue I/O')
    parser.add_argument('command', choices=('run', 'evaluate', 'bench', 'sample'), nargs='?', default='run')
    parser.add_argument('--policy', choices=POLICIES, default='toxicity')
    parser.add_argument('--scenario', choices=SCENARIOS, default='normal')
    parser.add_argument('--seed', type=int, default=1)
    parser.add_argument('--steps', type=int, default=300)
    parser.add_argument('--config', default='configs/default.json')
    parser.add_argument('--input', help='local JSONL replay; overrides generated feed')
    parser.add_argument('--output', default='artifacts')
    args = parser.parse_args()
    config = Config(**json.loads(Path(args.config).read_text()))
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    if args.command == 'evaluate':
        from .evaluation import evaluate
        evaluate(out, steps=args.steps, config=config)
    elif args.command == 'bench':
        from .evaluation import benchmark
        benchmark(out, steps=args.steps, config=config, policy=args.policy)
    else:
        events = read_jsonl(args.input) if args.input else generate(args.seed, args.scenario, args.steps)
        if args.command == 'sample':
            from dataclasses import asdict
            (out / 'sample.jsonl').write_text(''.join(json.dumps(asdict(e)) + '\n' for e in events))
        else:
            from .evaluation import metrics
            engine = Engine(args.policy, config).run(events)
            result = metrics(engine)
            (out / 'sample_result.json').write_text(json.dumps(result, indent=2) + '\n')
            print(json.dumps(result, indent=2))

if __name__ == '__main__':
    main()
