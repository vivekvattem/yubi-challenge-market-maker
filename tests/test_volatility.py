"""Numerical and causal checks for the fixed-parameter experimental policy."""
import math
import unittest

from yubi_mm.engine import Engine
from yubi_mm.model import Config, Event, SCENARIOS
from yubi_mm.scenarios import generate
from yubi_mm.volatility import GJRForecast, GJRParameters


class GJRForecastTests(unittest.TestCase):
    def test_exact_recurrence_in_doubled_mid_tick_units(self):
        parameters = GJRParameters(omega=.1, alpha=.1, gamma=.2, beta=.5, warmup=2, max_variance=100)
        model = GJRForecast(parameters)
        initial = .1 / (1 - .1 - .1 - .5)
        self.assertAlmostEqual(model.variance, initial)
        model.observe(0, 2000)
        model.observe(5, 2004)  # +2 ticks
        positive = .1 + .1 * 4 + .5 * initial
        self.assertAlmostEqual(model.variance, positive)
        model.observe(10, 1998)  # -3 ticks
        negative = .1 + (.1 + .2) * 9 + .5 * positive
        self.assertAlmostEqual(model.variance, negative)
        self.assertAlmostEqual(model.forecast(123), math.sqrt(negative))

    def test_equal_negative_shock_has_greater_variance(self):
        up, down = GJRForecast(), GJRForecast()
        up.observe(0, 2000)
        down.observe(0, 2000)
        up.observe(5, 2004)
        down.observe(5, 1996)
        self.assertGreater(down.variance, up.variance)
        self.assertAlmostEqual(down.variance - up.variance, up.parameters.gamma * 4)

    def test_fallback_until_exact_warmup_count(self):
        model = GJRForecast(GJRParameters(warmup=2))
        self.assertEqual(model.forecast(7.25), 7.25)
        model.observe(0, 2000)
        model.observe(5, 2002)
        self.assertEqual(model.observations, 1)
        self.assertEqual(model.forecast(6.5), 6.5)
        model.observe(10, 2000)
        self.assertEqual(model.observations, 2)
        self.assertAlmostEqual(model.forecast(6.5), math.sqrt(model.variance))

    def test_only_aligned_strictly_newer_source_books_enter_model(self):
        model = GJRForecast()
        model.observe(3, 9999)
        self.assertIsNone(model.ts)
        model.observe(10, 2000)
        model.observe(15, 2002)
        snapshot = (model.ts, model.mid2, model.observations, model.variance)
        for ts, mid2 in [(15, 5000), (10, 9000), (5, 100), (16, 3000), (19, 1000)]:
            model.observe(ts, mid2)
            self.assertEqual((model.ts, model.mid2, model.observations, model.variance), snapshot)
        model.observe(20, 2004)
        self.assertEqual(model.observations, 2)

    def test_gap_resets_variance_and_warmup_without_inventing_return(self):
        model = GJRForecast(GJRParameters(warmup=1))
        model.observe(0, 2000)
        model.observe(5, 1980)
        self.assertGreater(model.observations, 0)
        model.observe(20, 1000)
        self.assertEqual((model.ts, model.mid2, model.observations), (20, 1000, 0))
        self.assertAlmostEqual(model.variance, model._initial())
        self.assertEqual(model.forecast(9), 9)
        model.observe(25, 1000)
        self.assertEqual(model.observations, 1)
        self.assertAlmostEqual(model.variance, model.parameters.omega + model.parameters.beta * model._initial())

    def test_extreme_integer_shocks_remain_bounded_and_finite(self):
        model = GJRForecast(GJRParameters(warmup=1))
        model.observe(0, 2000)
        model.observe(5, 10**1000)
        self.assertEqual(model.variance, model.parameters.max_variance)
        self.assertTrue(math.isfinite(model.forecast(0)))
        model.observe(10, 2000)
        self.assertEqual(model.variance, model.parameters.max_variance)
        self.assertLessEqual(model.forecast(0), math.sqrt(model.parameters.max_variance))

    def test_invalid_parameters_rejected(self):
        invalid = [dict(omega=0), dict(omega=-1), dict(alpha=-.1), dict(gamma=-.1), dict(beta=-.1),
                   dict(alpha=.5, beta=.5, gamma=0), dict(max_variance=0), dict(max_variance=-1),
                   dict(omega=float('nan')), dict(beta=float('inf')), dict(gamma=True),
                   dict(interval=0), dict(interval=1.5), dict(interval=True), dict(warmup=0), dict(warmup=2.0)]
        for parameters in invalid:
            with self.subTest(parameters=parameters), self.assertRaises(ValueError):
                GJRParameters(**parameters)

    def test_invalid_observations_rejected_without_mutation(self):
        model = GJRForecast()
        model.observe(0, 2000)
        snapshot = (model.ts, model.mid2, model.observations, model.variance)
        for ts, mid2 in [(-1, 2000), (True, 2000), (5.0, 2000), (5, 0), (5, -1), (5, 1.5), (5, True)]:
            with self.subTest(ts=ts, mid2=mid2), self.assertRaises(ValueError):
                model.observe(ts, mid2)
            self.assertEqual((model.ts, model.mid2, model.observations, model.variance), snapshot)


class GJRPolicyTests(unittest.TestCase):
    def test_warmup_quotes_match_rolling_toxicity_policy(self):
        feed = generate(7, 'informed', 15)
        experimental = Engine('gjr_garch').run(feed)
        baseline = Engine('toxicity').run(feed)
        self.assertLess(experimental.gjr.observations, experimental.gjr.parameters.warmup)
        self.assertEqual(experimental.decisions, baseline.decisions)
        self.assertEqual(experimental.ledger.fills, baseline.ledger.fills)

    def test_warmed_up_model_changes_width_without_exceeding_risk(self):
        feed = [Event(i * 5, i, 'book', bid=998 - i * 4, ask=1002 - i * 4) for i in range(25)]
        experimental = Engine('gjr_garch').run(feed)
        baseline = Engine('toxicity').run(feed)
        self.assertGreaterEqual(experimental.gjr.observations, experimental.gjr.parameters.warmup)
        self.assertNotEqual(experimental.decisions[-1], baseline.decisions[-1])
        self.assertEqual(experimental.ledger.position, 0)
        experimental.assert_invariants()

    def test_future_perturbation_after_warmup_preserves_prior_decisions(self):
        feed = generate(23, 'informed', 75)
        boundary = 220
        prefix = [event for event in feed if event.ts <= boundary]
        changed_future = [Event(250, 10000, 'book', bid=200, ask=204),
                          Event(251, 10001, 'trade', price=190, qty=100, side=-1)]
        original = Engine('gjr_garch').run(feed)
        changed = Engine('gjr_garch').run(prefix + changed_future)
        warmed_prefix = Engine('gjr_garch').run(prefix)
        self.assertGreaterEqual(warmed_prefix.gjr.observations, warmed_prefix.gjr.parameters.warmup)
        self.assertEqual([decision for decision in original.decisions if decision[0] <= boundary],
                         [decision for decision in changed.decisions if decision[0] <= boundary])
        self.assertEqual([fill for fill in original.ledger.fills if fill.ts <= boundary],
                         [fill for fill in changed.ledger.fills if fill.ts <= boundary])

    def test_all_scenarios_deterministic_with_full_accounting_invariants(self):
        for scenario in SCENARIOS:
            with self.subTest(scenario=scenario):
                feed = generate(101, scenario, 90)
                a = Engine('gjr_garch').run(feed)
                b = Engine('gjr_garch').run(list(reversed(feed)))
                self.assertEqual(a.decisions, b.decisions)
                self.assertEqual(a.ledger.fills, b.ledger.fills)
                self.assertEqual(a.equity, b.equity)
                self.assertEqual((a.gjr.variance, a.gjr.observations), (b.gjr.variance, b.gjr.observations))
                self.assertTrue(math.isfinite(a.gjr.variance))
                a.assert_invariants()


if __name__ == '__main__':
    unittest.main()
