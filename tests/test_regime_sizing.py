"""Research size gate uses causal signed-volume observations and fixed prices."""
import unittest
from unittest.mock import patch

from scripts.regime_sizing import FlowGate, GateConfig, SizingEngine
from scripts.research_quote_sizing import tapered_quotes
from scripts.regime_scenarios import make_feed
from yubi_mm.engine import Engine
from yubi_mm.model import Config, Event, SCENARIOS
from yubi_mm.scenarios import generate
from yubi_mm.strategy import State, quotes


class FlowGateTests(unittest.TestCase):
    def test_warmup_requires_minimum_observations(self):
        gate = FlowGate()
        for _ in range(gate.config.minimum - 1):
            gate.observe(1, 20)
            self.assertEqual(gate.direction(), 0)
        gate.observe(1, 20)
        self.assertEqual(gate.direction(), 1)

    def test_balanced_volume_has_no_direction(self):
        gate = FlowGate()
        for side in (1, -1) * 10:
            gate.observe(side, 5)
        self.assertEqual(gate.direction(), 0)
        self.assertFalse(gate.protects(1, 15))
        self.assertFalse(gate.protects(-1, -15))

    def test_volume_imbalance_alone_without_persistence_is_insufficient(self):
        gate = FlowGate()
        gate.observe(1, 100)
        for _ in range(7):
            gate.observe(-1, 1)
        self.assertGreater(abs(sum(gate.flow)) / sum(abs(x) for x in gate.flow), gate.config.imbalance)
        self.assertEqual(gate.direction(), 0)

    def test_count_persistence_alone_without_volume_imbalance_is_insufficient(self):
        gate = FlowGate()
        for _ in range(7):
            gate.observe(1, 1)
        gate.observe(-1, 6)
        self.assertGreater(7 / 8, gate.config.persistence)
        self.assertEqual(gate.direction(), 0)

    def test_persistent_flow_protects_only_adverse_inventory_increasing_side(self):
        for flow_direction in (1, -1):
            gate = FlowGate()
            for _ in range(8):
                gate.observe(flow_direction, 3)
            self.assertEqual(gate.direction(), flow_direction)
            for position in (-15, 0, 15):
                for quote_side in (-1, 1):
                    expected = quote_side * position > 0 and quote_side == -flow_direction
                    with self.subTest(flow=flow_direction, position=position, side=quote_side):
                        self.assertEqual(gate.protects(quote_side, position), expected)

    def test_reversal_exits_then_reactivates_opposite_direction(self):
        gate = FlowGate(GateConfig(window=4, minimum=4, imbalance=.5, persistence=.75))
        for _ in range(4):
            gate.observe(-1, 1)
        self.assertEqual(gate.direction(), -1)
        gate.observe(1, 1)
        self.assertEqual(gate.direction(), -1)
        gate.observe(1, 1)
        self.assertEqual(gate.direction(), 0)
        gate.observe(1, 1)
        self.assertEqual(gate.direction(), 1)
        self.assertEqual(len(gate.flow), 4)
        self.assertFalse(gate.protects(1, 15))
        self.assertTrue(gate.protects(-1, -15))

    def test_invalid_config_counts_thresholds_and_nan_are_rejected(self):
        invalid = [dict(window=0), dict(minimum=0), dict(window=3, minimum=4), dict(window=True),
                   dict(minimum=1.0), dict(imbalance=0), dict(imbalance=1.01),
                   dict(persistence=.5), dict(persistence=1.01),
                   dict(imbalance=float('nan')), dict(persistence=float('nan')),
                   dict(imbalance=float('inf')), dict(persistence=float('-inf')),
                   dict(imbalance=True), dict(persistence=True)]
        for config in invalid:
            with self.subTest(config=config), self.assertRaises(ValueError):
                GateConfig(**config)

    def test_bad_trade_does_not_mutate_gate(self):
        gate = FlowGate()
        gate.observe(1, 3)
        for side, quantity in [(0, 1), (True, 1), (1.0, 1), (-1, 0), (-1, -1), (1, 1.5), (1, True)]:
            with self.subTest(side=side, quantity=quantity), self.assertRaises(ValueError):
                gate.observe(side, quantity)
            self.assertEqual(list(gate.flow), [3])


class SizingEngineTests(unittest.TestCase):
    def test_gated_sizes_reuse_exact_fixed_price_proposals(self):
        config = Config()
        for flow_direction, position in [(-1, 15), (1, -15), (-1, -15), (1, 15), (1, 0)]:
            engine = SizingEngine('gated', config)
            for _ in range(8):
                engine.gate.observe(flow_direction, 3)
            state = State(50, 998, 1002, position, 100, flow_direction, True)
            proposed = engine._research_quotes('fixed', state, config)
            baseline = quotes('fixed', state, config)
            self.assertEqual([(side, price) for side, price, _ in proposed], [(side, price) for side, price, _ in baseline])
            expected = {side: quantity for side, _, quantity in tapered_quotes('fixed', state, config)}
            for side, _, quantity in proposed:
                protected = side * position > 0 and side == -flow_direction
                self.assertEqual(quantity, expected[side] if protected else config.size)
            self.assertEqual(engine.protected_quotes, sum(side * position > 0 and side == -flow_direction for side in (-1, 1)))

    def test_fixed_mode_matches_original_engine_exactly(self):
        feed = generate(71, 'sweep', 100)
        original = Engine('fixed').run(feed)
        research = SizingEngine('fixed').run(feed)
        self.assertEqual(original.decisions, research.decisions)
        self.assertEqual(original.ledger.fills, research.ledger.fills)
        self.assertEqual(original.equity, research.equity)
        self.assertEqual(original.orders, research.orders)
        self.assertEqual(research.reduced_quotes, 0)

    def test_always_mode_exactly_reproduces_previous_taper_harness(self):
        for scenario in SCENARIOS:
            with self.subTest(scenario=scenario):
                feed = generate(73, scenario, 100)
                with patch('yubi_mm.engine.quotes', tapered_quotes):
                    previous = Engine('fixed').run(feed)
                research = SizingEngine('always').run(feed)
                self.assertEqual(previous.decisions, research.decisions)
                self.assertEqual(previous.ledger.fills, research.ledger.fills)
                self.assertEqual(previous.equity, research.equity)
                self.assertEqual(previous.orders, research.orders)

    def test_future_changes_preserve_earlier_quotes_fills_and_gate_trace(self):
        original_feed = generate(79, 'sweep', 80)
        cutoff = 220
        prefix = [event for event in original_feed if event.ts <= cutoff]
        new_future = [Event(250, 10000, 'book', bid=198, ask=202),
                      Event(251, 10001, 'trade', price=197, qty=100, side=-1)]
        a = SizingEngine('gated').run(original_feed)
        b = SizingEngine('gated').run(prefix + new_future)
        self.assertTrue(any(signal for ts, signal in a.gate_trace if ts <= cutoff))
        self.assertEqual([d for d in a.decisions if d[0] <= cutoff], [d for d in b.decisions if d[0] <= cutoff])
        self.assertEqual([d for d in a.gate_trace if d[0] <= cutoff], [d for d in b.gate_trace if d[0] <= cutoff])
        self.assertEqual([f for f in a.ledger.fills if f.ts <= cutoff], [f for f in b.ledger.fills if f.ts <= cutoff])

    def test_book_and_timer_events_do_not_supply_hidden_flow_labels(self):
        engine = SizingEngine('gated').run([Event(i * 5, i, 'book', bid=98+i, ask=102+i) for i in range(12)] + [Event(100, 100, 'timer')])
        self.assertEqual(list(engine.gate.flow), [])
        self.assertTrue(all(signal == 0 for _, signal in engine.gate_trace))
        self.assertEqual(engine.gate_metrics()['gate_signal_decisions'], 0)

    def test_replays_are_deterministic_and_preserve_all_accounting_invariants(self):
        for scenario in SCENARIOS:
            with self.subTest(scenario=scenario):
                feed = generate(83, scenario, 90)
                a = SizingEngine('gated').run(feed)
                b = SizingEngine('gated').run(list(reversed(feed)))
                self.assertEqual(a.decisions, b.decisions)
                self.assertEqual(a.gate_trace, b.gate_trace)
                self.assertEqual(a.ledger.fills, b.ledger.fills)
                self.assertEqual(a.equity, b.equity)
                self.assertEqual(a.gate_metrics(), b.gate_metrics())
                a.assert_invariants()
                self.assertLessEqual(max((abs(position) for _, _, position in a.equity), default=0), a.config.limit)

    def test_unknown_research_policy_is_rejected(self):
        with self.assertRaises(ValueError):
            SizingEngine('future_scenario_label')


class RandomizedSweepDevelopmentTests(unittest.TestCase):
    # Development-only seeds; never inspect final evaluation seeds here.
    SEEDS = range(900, 912)

    def test_development_feeds_and_labels_are_reproducible_and_valid(self):
        event_fields = {'ts', 'seq', 'kind', 'bid', 'ask', 'price', 'qty', 'side', 'source_ts'}
        for seed in self.SEEDS:
            with self.subTest(seed=seed):
                feed, labels = make_feed(seed, 'randomized_sweep')
                repeat_feed, repeat_labels = make_feed(seed, 'randomized_sweep')
                self.assertEqual(feed, repeat_feed)
                self.assertEqual(labels, repeat_labels)
                self.assertEqual(len(feed), 900)
                self.assertEqual(len({event.seq for event in feed}), len(feed))
                for event in feed:
                    event.validate()
                    self.assertEqual(set(vars(event)), event_fields)
                    self.assertFalse({'onset_step', 'duration_steps', 'direction'} & set(vars(event)))

    def test_frozen_ranges_and_varied_regime_controls_across_development_seeds(self):
        onsets, durations, directions = set(), set(), set()
        for seed in self.SEEDS:
            _, labels = make_feed(seed, 'randomized_sweep')
            self.assertGreaterEqual(labels['onset_step'], 30)
            self.assertLessEqual(labels['onset_step'], 80)
            self.assertGreaterEqual(labels['duration_steps'], 35)
            self.assertLessEqual(labels['duration_steps'], 90)
            self.assertIn(labels['direction'], (-1, 1))
            onsets.add(labels['onset_step'])
            durations.add(labels['duration_steps'])
            directions.add(labels['direction'])
        self.assertGreater(len(onsets), 1)
        self.assertGreater(len(durations), 1)
        self.assertEqual(directions, {-1, 1})

    def test_active_prints_match_evaluator_labels_and_frozen_quantity_ranges(self):
        for seed in self.SEEDS:
            with self.subTest(seed=seed):
                feed, labels = make_feed(seed, 'randomized_sweep')
                active_trades = 0
                for event in feed:
                    if event.kind != 'trade':
                        continue
                    step = event.ts // 5
                    active = labels['onset_step'] <= step < labels['onset_step'] + labels['duration_steps']
                    if active:
                        active_trades += 1
                        self.assertEqual(event.side, labels['direction'])
                        self.assertGreaterEqual(event.qty, 10)
                        self.assertLessEqual(event.qty, 20)
                    else:
                        self.assertGreaterEqual(event.qty, 1)
                        self.assertLessEqual(event.qty, 9)
                self.assertEqual(active_trades, labels['duration_steps'])


if __name__ == '__main__':
    unittest.main()
