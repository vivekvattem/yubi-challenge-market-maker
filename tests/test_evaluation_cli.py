import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from yubi_mm.engine import Engine
from yubi_mm.evaluation import metrics, percentile
from yubi_mm.model import Config, Event


class EvaluationTests(unittest.TestCase):
    def test_signed_markouts_by_side_and_tail_censoring(self):
        engine = Engine(config=Config(queue_ahead=0, fee_bps=0))
        engine.run([Event(0, 0, 'book', bid=98, ask=102),
                    Event(3, 1, 'trade', price=97, qty=1, side=-1),
                    Event(4, 2, 'trade', price=103, qty=1, side=1),
                    Event(10, 3, 'book', bid=102, ask=106)])
        result = metrics(engine)
        self.assertEqual(result['markouts']['buy_5']['mean_ticks'], 6)
        self.assertEqual(result['markouts']['sell_5']['mean_ticks'], -2)
        self.assertIsNone(result['markouts']['buy_20']['mean_ticks'])
        self.assertEqual(result['markouts']['buy_20']['censored_qty'], 1)
        self.assertEqual(result['net_pnl_ticks'], 4)
        self.assertEqual(result['peak_inventory_lots'], 1)
        self.assertEqual(result['filled_qty'], 2)
        self.assertEqual(result['risk_breaches'], 0)

    def test_empty_report_and_percentiles_are_finite(self):
        result = metrics(Engine())
        self.assertEqual(result['net_pnl_ticks'], 0)
        self.assertEqual(result['fill_rate'], 0)
        self.assertEqual(result['latency_p99_ns'], 0)
        self.assertEqual(percentile([1, 3], .5), 2)
        self.assertEqual(percentile([], .99), 0)


class CLITests(unittest.TestCase):
    def test_cli_generates_and_replays_local_sample(self):
        root = Path(__file__).resolve().parents[1]
        environment = dict(os.environ, PYTHONPATH=str(root / 'src'))
        with tempfile.TemporaryDirectory() as directory:
            command = [sys.executable, '-m', 'yubi_mm.cli']
            sample = subprocess.run(command + ['sample', '--steps', '20', '--output', directory], cwd=root, env=environment, text=True, capture_output=True)
            self.assertEqual(sample.returncode, 0, sample.stderr)
            feed = Path(directory) / 'sample.jsonl'
            self.assertEqual(len(feed.read_text().splitlines()), 60)
            replay = subprocess.run(command + ['run', '--input', str(feed), '--output', directory], cwd=root, env=environment, text=True, capture_output=True)
            self.assertEqual(replay.returncode, 0, replay.stderr)
            printed = json.loads(replay.stdout)
            saved = json.loads((Path(directory) / 'sample_result.json').read_text())
            self.assertEqual(printed, saved)
            self.assertEqual(printed['decisions'], 60)
            self.assertEqual(printed['risk_breaches'], 0)

    def test_cli_rejects_unknown_policy(self):
        root = Path(__file__).resolve().parents[1]
        environment = dict(os.environ, PYTHONPATH=str(root / 'src'))
        result = subprocess.run([sys.executable, '-m', 'yubi_mm.cli', '--policy', 'magic'], cwd=root, env=environment, text=True, capture_output=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn('invalid choice', result.stderr)


if __name__ == '__main__':
    unittest.main()
