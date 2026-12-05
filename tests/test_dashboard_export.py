"""Dashboard evidence must remain deterministic and faithful to the core engine."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts.export_dashboard_data import export
from yubi_mm.engine import Engine
from yubi_mm.evaluation import metrics, _source_digest
from yubi_mm.model import Config, POLICIES, SCENARIOS
from yubi_mm.scenarios import generate

TIMING_FIELDS = {'latency_p50_ns', 'latency_p95_ns', 'latency_p99_ns', 'processing_events_per_second'}


class SnapshotOracle(Engine):
    def __init__(self, policy, config):
        super().__init__(policy, config)
        self.snapshots = []
        self.previous_fill_count = 0

    def _decide(self):
        super()._decide()
        self.snapshots.append({
            't': self.now,
            'quotes': [list(quote) for quote in self.decisions[-1][1]],
            'pos': self.ledger.position,
            'cashTicks': self.ledger.cash / 10000,
            'pnl': (self.ledger.cash + self.ledger.position * (self.bid + self.ask) * 5000) / 10000,
            'feesTicks': self.ledger.fees / 10000,
            'fillCount': len(self.ledger.fills),
            'filledLots': sum(fill.qty for fill in self.ledger.fills),
            'buyExposure': self.exposure(1),
            'sellExposure': self.exposure(-1),
            'orders': [[order.oid, order.side, order.price, order.remaining, order.status, order.canceling]
                       for order in self.orders.values() if order.status in ('pending', 'live')],
            'newFills': [[fill.side, fill.price, fill.qty, fill.fee / 10000]
                         for fill in self.ledger.fills[self.previous_fill_count:]],
        })
        self.previous_fill_count = len(self.ledger.fills)


class DashboardExportTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.first = self.root / 'first'
        self.manifest = export(self.first, seed=701, steps=10)

    def test_export_repeats_identical_bytes_and_records_core_provenance(self):
        second = self.root / 'second'
        other_manifest = export(second, seed=701, steps=10)
        first_files = {path.relative_to(self.first): path.read_bytes() for path in self.first.rglob('*.json')}
        second_files = {path.relative_to(second): path.read_bytes() for path in second.rglob('*.json')}
        self.assertEqual(self.manifest, other_manifest)
        self.assertEqual(first_files, second_files)
        self.assertEqual(len(first_files), len(SCENARIOS) + 1)
        self.assertEqual(self.manifest['sourceSha256'], _source_digest())
        if self.manifest['sourceCommit'] is not None:
            self.assertRegex(self.manifest['sourceCommit'], r'^[0-9a-f]{40}$')
        for scenario in self.manifest['scenarios']:
            self.assertEqual(scenario['sha256'], hashlib.sha256((self.first / scenario['file']).read_bytes()).hexdigest())
        self.assertEqual(json.loads((self.first / 'manifest.json').read_text()), self.manifest)

    def test_all_policies_final_economics_and_frames_match_independent_core_replay(self):
        config = Config(**self.manifest['config'])
        for scenario in SCENARIOS:
            document = json.loads((self.first / f'{scenario}.json').read_text())
            feed = generate(701, scenario, 10)
            self.assertEqual([event['t'] for event in document['events']], [event.ts for event in feed])
            self.assertEqual(len(document['events']), 30)
            self.assertEqual(set(document['strategies']), set(POLICIES))
            for policy in POLICIES:
                with self.subTest(scenario=scenario, policy=policy):
                    strategy = document['strategies'][policy]
                    oracle = SnapshotOracle(policy, config).run(feed)
                    expected_metrics = {key: value for key, value in metrics(oracle).items() if key not in TIMING_FIELDS}
                    self.assertEqual(strategy['final'], expected_metrics)
                    self.assertEqual(len(strategy['frames']), len(feed))
                    for expected, actual in zip(oracle.snapshots, strategy['frames']):
                        for key, value in expected.items():
                            if key == 't':
                                continue
                            self.assertEqual(actual[key], value, (scenario, policy, key, expected['t']))
                        self.assertLessEqual(actual['pos'] + actual['buyExposure'], config.limit)
                        self.assertGreaterEqual(actual['pos'] - actual['sellExposure'], -config.limit)
                        self.assertLessEqual(abs(actual['pos']), config.limit)

    def test_future_feed_extension_cannot_change_earlier_dashboard_decisions(self):
        extended = self.root / 'extended'
        export(extended, seed=701, steps=15)
        for scenario in SCENARIOS:
            prefix = json.loads((self.first / f'{scenario}.json').read_text())
            longer = json.loads((extended / f'{scenario}.json').read_text())
            count = len(prefix['events'])
            self.assertEqual(prefix['events'], longer['events'][:count])
            for policy in POLICIES:
                with self.subTest(scenario=scenario, policy=policy):
                    self.assertEqual(prefix['strategies'][policy]['frames'], longer['strategies'][policy]['frames'][:count])


    def assert_gitless_export_retains_evidence(self, failure, directory):
        destination = self.root / directory
        with patch('scripts.export_dashboard_data.subprocess.run', side_effect=failure) as git_run:
            manifest = export(destination, seed=701, steps=4)
        git_run.assert_called_once()
        self.assertIsNone(manifest['sourceCommit'])
        self.assertEqual(manifest['sourceSha256'], _source_digest())
        self.assertRegex(manifest['exporterSha256'], r'^[0-9a-f]{64}$')
        self.assertRegex(manifest['evaluation']['artifactSha256'], r'^[0-9a-f]{64}$')
        self.assertEqual(json.loads((destination / 'manifest.json').read_text())['sourceCommit'], None)
        config = Config(**manifest['config'])
        self.assertEqual(len(manifest['scenarios']), len(SCENARIOS))
        for scenario in manifest['scenarios']:
            content = (destination / scenario['file']).read_bytes()
            self.assertEqual(scenario['sha256'], hashlib.sha256(content).hexdigest())
            payload = json.loads(content)
            self.assertEqual(len(payload['events']), 12)
            feed = generate(701, scenario['id'], 4)
            for policy in POLICIES:
                oracle = Engine(policy, config).run(feed)
                expected = {key: value for key, value in metrics(oracle).items() if key not in TIMING_FIELDS}
                self.assertEqual(payload['strategies'][policy]['final'], expected)
                self.assertEqual(len(payload['strategies'][policy]['frames']), 12)

    def test_missing_git_executable_keeps_hashes_and_replay_parity(self):
        self.assert_gitless_export_retains_evidence(FileNotFoundError('git executable is absent'), 'no-git')

    def test_non_checkout_keeps_hashes_and_replay_parity(self):
        failure = subprocess.CalledProcessError(128, ['git', 'rev-parse', 'HEAD'], stderr='not a git repository')
        self.assert_gitless_export_retains_evidence(failure, 'no-checkout')


if __name__ == '__main__':
    unittest.main()
