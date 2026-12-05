"""Behavioral parity and corruption detection for the research engine only."""
from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys
import unittest

from scripts.optimized_engine import OptimizedEngine, ReconciledLedger
from scripts.regime_sizing import SizingEngine
from yubi_mm.adapter import read_jsonl
from yubi_mm.engine import Engine
from yubi_mm.evaluation import metrics
from yubi_mm.model import Config, Event, POLICIES, SCENARIOS
from yubi_mm.scenarios import generate


class FastSizing(SizingEngine, OptimizedEngine):
    pass


class EngineComparison(unittest.TestCase):
    def assert_same_replay(self, oracle, candidate):
        for field in ('decisions', 'orders', 'equity', 'mid_history', 'seen_events', 'now',
                      'bid', 'ask', 'book_ts', 'submitted_qty', 'suppressed', 'breaches'):
            self.assertEqual(getattr(oracle, field), getattr(candidate, field), field)
        for field in ('fills', 'seen', 'cash', 'position', 'fees'):
            self.assertEqual(getattr(oracle.ledger, field), getattr(candidate.ledger, field), 'ledger.' + field)
        self.assertEqual(list(oracle.flow), list(candidate.flow))
        self.assertEqual(list(oracle.mids), list(candidate.mids))
        for side in (-1, 1):
            self.assertEqual(oracle.exposure(side), candidate.exposure(side))
        candidate.assert_invariants()
        candidate.audit_full()


class OptimizedParityTests(EngineComparison):
    def test_all_policies_scenarios_configs_and_seeds_match_oracle(self):
        configs = [Config(), Config(limit=7, size=4, fee_bps=3, queue_ahead=0),
                   Config(ack_latency=4, cancel_latency=6, stale_after=7, queue_ahead=3)]
        for policy in POLICIES:
            for scenario in SCENARIOS:
                for config in configs:
                    for seed in (41, 57):
                        with self.subTest(policy=policy, scenario=scenario, config=config, seed=seed):
                            feed = generate(seed, scenario, 80)
                            self.assert_same_replay(Engine(policy, config).run(feed), OptimizedEngine(policy, config).run(feed))

    def test_cancel_fill_ack_races_and_marketable_rejection_match(self):
        cases = [
            (Config(queue_ahead=0, cancel_latency=3), [Event(0, 0, 'book', bid=98, ask=102), Event(3, 1, 'book', bid=99, ask=103), Event(4, 2, 'trade', price=97, qty=1, side=-1), Event(6, 3, 'trade', price=97, qty=1, side=-1)]),
            (Config(ack_latency=8, cancel_latency=1), [Event(0, 0, 'book', bid=98, ask=102), Event(1, 1, 'book', bid=99, ask=103)]),
            (Config(ack_latency=2, cancel_latency=10, queue_ahead=0), [Event(0, 0, 'book', bid=98, ask=102), Event(1, 1, 'book', bid=93, ask=97), Event(3, 2, 'trade', price=96, qty=10, side=-1)]),
        ]
        for config, feed in cases:
            with self.subTest(config=config):
                self.assert_same_replay(Engine(config=config).run(feed), OptimizedEngine(config=config).run(feed))

    def test_zero_latency_external_ties_and_bursts_match(self):
        config = Config(ack_latency=0, cancel_latency=0, queue_ahead=0, limit=5, size=5)
        feed = [Event(0, 0, 'book', bid=98, ask=102), Event(0, 1, 'trade', price=97, qty=20, side=-1),
                Event(1, 2, 'trade', price=97, qty=2, side=-1), Event(1, 3, 'trade', price=97, qty=20, side=-1),
                Event(2, 4, 'book', bid=101, ask=105), Event(2, 5, 'trade', price=110, qty=20, side=1)]
        self.assert_same_replay(Engine(config=config).run(feed), OptimizedEngine(config=config).run(list(reversed(feed))))

    def test_stale_gap_duplicates_and_incremental_clock_match(self):
        feed = [Event(0, 0, 'book', bid=98, ask=102), Event(100, 1, 'timer'), Event(101, 2, 'timer'),
                Event(110, 3, 'book', bid=99, ask=103), Event(111, 4, 'book', bid=1, ask=3, source_ts=5),
                Event(115, 5, 'trade', price=98, qty=4, side=-1)]
        a, b = Engine().run(feed + feed), OptimizedEngine().run(feed + feed)
        self.assert_same_replay(a, b)
        for engine in (a, b):
            with self.assertRaises(ValueError):
                engine.run([Event(10, 100, 'timer')])
        self.assert_same_replay(a, b)
        fresh = [Event(130, 101, 'book', bid=98, ask=102)]
        self.assert_same_replay(a.run(fresh), b.run(fresh))

    def test_rejected_input_batch_leaves_caches_and_retry_unchanged(self):
        candidate = OptimizedEngine()
        valid = Event(0, 0, 'book', bid=98, ask=102)
        with self.assertRaises(ValueError):
            candidate.run([valid, Event(1, 1, 'book', bid=102, ask=98)])
        self.assertEqual(candidate.seen_events, {})
        self.assertEqual(candidate._active, {})
        self.assertEqual(candidate._reserved, {-1: 0, 1: 0})
        self.assert_same_replay(Engine().run([valid]), candidate.run([valid]))

    def test_research_sizing_mro_preserves_all_modes(self):
        for sizing in ('fixed', 'always', 'gated'):
            for scenario in SCENARIOS:
                with self.subTest(sizing=sizing, scenario=scenario):
                    feed = generate(71, scenario, 100)
                    oracle = SizingEngine(sizing).run(feed)
                    candidate = FastSizing(sizing).run(feed)
                    self.assertIsInstance(candidate.ledger, ReconciledLedger)
                    self.assert_same_replay(oracle, candidate)
                    self.assertEqual(oracle.gate_trace, candidate.gate_trace)
                    self.assertEqual(oracle.gate_metrics(), candidate.gate_metrics())


class OptimizedAccountingTests(unittest.TestCase):
    def engine_with_direct_fill(self, audit_interval=1024):
        engine = OptimizedEngine(audit_interval=audit_interval)
        engine.bid, engine.ask, engine.book_ts = 98, 102, 0
        order = engine.submit(1, 99, 3)
        order.status = 'live'
        engine.ledger.apply(order, 'direct', 0, 2, 1)
        return engine, order

    def test_direct_partial_full_duplicate_and_invalid_fill_update_cache_once(self):
        engine, order = self.engine_with_direct_fill()
        self.assertEqual(engine.exposure(1), 1)
        self.assertEqual(engine.ledger.position, 2)
        self.assertEqual(engine.ledger.expected_fills, 1)
        snapshot = (engine.ledger.cash, engine.ledger.fees, engine.exposure(1), engine.ledger.expected_fills)
        self.assertFalse(engine.ledger.apply(order, 'direct', 1, 2, 1))
        self.assertEqual(snapshot, (engine.ledger.cash, engine.ledger.fees, engine.exposure(1), engine.ledger.expected_fills))
        with self.assertRaises(ValueError):
            engine.ledger.apply(order, 'overfill', 1, 2, 1)
        self.assertEqual(snapshot, (engine.ledger.cash, engine.ledger.fees, engine.exposure(1), engine.ledger.expected_fills))
        engine.ledger.apply(order, 'last', 2, 1, 1)
        self.assertEqual(engine.exposure(1), 0)
        self.assertNotIn(order.oid, engine._active)
        engine.assert_invariants()
        engine.audit_full()

    def test_pending_cancel_keeps_reserved_risk_until_ack(self):
        engine = OptimizedEngine(config=Config(limit=4))
        engine.bid, engine.ask, engine.book_ts = 98, 102, 0
        order = engine.submit(1, 99, 4)
        engine.cancel(order)
        self.assertEqual(engine.exposure(1), 4)
        self.assertIsNone(engine.submit(1, 98, 1))
        engine.run([])
        self.assertEqual(order.status, 'canceled')
        self.assertEqual(engine.exposure(1), 0)
        self.assertNotIn(order.oid, engine._active)

    def test_running_cash_position_and_fee_corruption_detected_each_check(self):
        for field in ('cash', 'position', 'fees'):
            engine, _ = self.engine_with_direct_fill()
            setattr(engine.ledger, field, getattr(engine.ledger, field) + 1)
            with self.subTest(field=field), self.assertRaises(AssertionError):
                engine.assert_invariants()

    def test_cash_corruption_inside_event_fails_before_completion(self):
        class BrokenEventEngine(OptimizedEngine):
            def _external(self, event):
                super()._external(event)
                self.ledger.cash += 1
        with self.assertRaises(AssertionError):
            BrokenEventEngine().run([Event(0, 0, 'book', bid=98, ask=102)])

    def test_reserved_cache_and_missing_active_entry_detected(self):
        engine, order = self.engine_with_direct_fill()
        engine._reserved[1] += 1
        with self.assertRaises(AssertionError):
            engine.assert_invariants()
        engine._reserved[1] -= 1
        del engine._active[order.oid]
        with self.assertRaises(AssertionError):
            engine.assert_invariants()

    def test_full_audit_detects_hidden_live_order_even_if_both_caches_removed(self):
        engine, order = self.engine_with_direct_fill()
        del engine._active[order.oid]
        engine._reserved[1] = 0
        with self.assertRaises(AssertionError):
            engine.audit_full()

    def test_periodic_audit_detects_historical_fill_corruption(self):
        engine, _ = self.engine_with_direct_fill(audit_interval=2)
        engine.assert_invariants()
        self.assertEqual(engine.full_audits, 0)
        engine.ledger.fills[0] = replace(engine.ledger.fills[0], price=100)
        with self.assertRaises(AssertionError):
            engine.assert_invariants()

    def test_full_audit_detects_fill_identifier_and_terminal_quantity_corruption(self):
        engine, order = self.engine_with_direct_fill()
        engine.ledger.fills[0] = replace(engine.ledger.fills[0], fid='tampered')
        with self.assertRaises(AssertionError):
            engine.audit_full()
        engine, order = self.engine_with_direct_fill()
        engine.ledger.apply(order, 'last', 1, 1, 1)
        order.remaining = -1
        with self.assertRaises(AssertionError):
            engine.audit_full()

    def test_completion_always_runs_full_audit_and_periodic_schedule_is_exact(self):
        engine = OptimizedEngine(audit_interval=2).run([Event(0, 0, 'timer'), Event(1, 1, 'timer'), Event(2, 2, 'timer')])
        self.assertEqual(engine._checks, 3)
        self.assertEqual(engine.full_audits, 2)
        empty = OptimizedEngine().run([])
        self.assertEqual(empty.full_audits, 1)

    def test_audit_interval_validation(self):
        for interval in (0, -1, 1.5, True, None):
            with self.subTest(interval=interval), self.assertRaises(ValueError):
                OptimizedEngine(audit_interval=interval)


class OptimizedCLITests(unittest.TestCase):
    def test_script_replays_persisted_sample_with_exact_economic_metrics(self):
        root = Path(__file__).resolve().parents[1]
        sample = root / 'data/sample/sample.jsonl'
        result = subprocess.run([sys.executable, str(root / 'scripts/run_optimized.py'),
                                 '--input', str(sample), '--policy', 'toxicity'],
                                cwd=root, text=True, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report['engine'], 'optimized_research')
        self.assertEqual(report['audit_interval'], 1024)
        self.assertGreaterEqual(report['full_historical_audits'], 1)
        config = Config(**json.loads((root / 'configs/default.json').read_text()))
        baseline = metrics(Engine('toxicity', config).run(read_jsonl(sample)))
        timing_fields = {'latency_p50_ns', 'latency_p95_ns', 'latency_p99_ns', 'processing_events_per_second'}
        self.assertEqual({key: value for key, value in report['metrics'].items() if key not in timing_fields},
                         {key: value for key, value in baseline.items() if key not in timing_fields})

    def test_script_rejects_zero_audit_interval(self):
        root = Path(__file__).resolve().parents[1]
        result = subprocess.run([sys.executable, str(root / 'scripts/run_optimized.py'),
                                 '--input', str(root / 'data/sample/sample.jsonl'),
                                 '--audit-interval', '0'], cwd=root, text=True,
                                capture_output=True, timeout=30)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('audit_interval must be a positive integer', result.stderr)
        self.assertEqual(result.stdout, '')


if __name__ == '__main__':
    unittest.main()
