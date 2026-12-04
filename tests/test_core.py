import json
from pathlib import Path
import tempfile
import unittest

from yubi_mm.adapter import read_jsonl
from yubi_mm.engine import Engine
from yubi_mm.model import Config, Event, Ledger, Order, POLICIES, SCENARIOS
from yubi_mm.scenarios import generate
from yubi_mm.strategy import State, quotes


class LedgerTests(unittest.TestCase):
    def test_partial_fill_and_duplicate_are_atomic(self):
        ledger = Ledger()
        order = Order(1, 1, 999, 4, 4, status='live')
        self.assertTrue(ledger.apply(order, 'f1', 1, 2, 3))
        snapshot = (ledger.cash, ledger.position, ledger.fees, order.remaining)
        self.assertFalse(ledger.apply(order, 'f1', 2, 2, 3))
        self.assertEqual(snapshot, (ledger.cash, ledger.position, ledger.fees, order.remaining))
        self.assertEqual(snapshot, (-999 * 2 * 10000 - 5994, 2, 5994, 2))
        ledger.apply(order, 'f2', 3, 2, 3)
        self.assertEqual(order.status, 'filled')

    def test_overfill_rejected_before_mutation(self):
        ledger = Ledger()
        order = Order(1, -1, 1001, 2, 2, status='live')
        with self.assertRaises(ValueError):
            ledger.apply(order, 'over', 1, 3, 1)
        self.assertEqual((ledger.cash, ledger.position, order.remaining, ledger.fills, ledger.seen), (0, 0, 2, [], set()))

    def test_round_trip_conservation(self):
        ledger = Ledger()
        buy = Order(1, 1, 998, 2, 2, status='live')
        sell = Order(2, -1, 1002, 2, 2, status='live')
        ledger.apply(buy, 'buy', 1, 2, 1)
        ledger.apply(sell, 'sell', 2, 2, 1)
        self.assertEqual(ledger.position, 0)
        self.assertEqual(ledger.fees, 4000)
        self.assertEqual(ledger.cash, 76000)

    def test_negative_fee_rejected_atomically(self):
        ledger = Ledger()
        order = Order(1, 1, 100, 2, 2, status='live')
        with self.assertRaises(ValueError):
            ledger.apply(order, 'negative-fee', 1, 1, -1)
        self.assertEqual((ledger.cash, ledger.position, order.remaining, ledger.seen), (0, 0, 2, set()))

    def test_pending_order_cannot_fill(self):
        with self.assertRaises(ValueError):
            Ledger().apply(Order(1, 1, 100, 2, 2), 'f', 1, 1, 0)


class RiskLifecycleTests(unittest.TestCase):
    def test_pending_and_canceling_exposure_reserved(self):
        engine = Engine(config=Config(limit=4))
        engine.bid, engine.ask, engine.book_ts = 98, 102, 0
        order = engine.submit(1, 99, 4)
        engine.cancel(order)
        self.assertEqual(engine.exposure(1), 4)
        self.assertIsNone(engine.submit(1, 98, 1))
        engine.run([])
        self.assertEqual(order.status, 'canceled')
        self.assertEqual(engine.exposure(1), 0)

    def test_crossing_pending_replacement_rejected(self):
        engine = Engine()
        ask = engine.submit(-1, 101, 2)
        engine.cancel(ask)
        self.assertIsNone(engine.submit(1, 101, 1))
        self.assertIsNone(engine.submit(1, 102, 1))
        self.assertIsNotNone(engine.submit(1, 100, 1))
        engine.assert_invariants()

    def test_boundary_position_accounts_for_other_live_exposure(self):
        engine = Engine(config=Config(limit=4))
        order = engine.submit(1, 99, 3)
        order.status = 'live'
        engine.ledger.apply(order, 'f', 0, 2, 0)
        self.assertEqual(engine.exposure(1), 1)
        extra = engine.submit(1, 98, 100)
        self.assertEqual(extra.qty, 1)
        self.assertIsNone(engine.submit(1, 97, 1))
        engine.assert_invariants()

    def test_partial_fill_during_cancellation(self):
        engine = Engine(config=Config(queue_ahead=0, cancel_latency=3))
        events = [Event(0, 0, 'book', bid=98, ask=102),
                  Event(3, 1, 'book', bid=99, ask=103),
                  Event(4, 2, 'trade', price=97, qty=1, side=-1)]
        engine.run(events)
        old_bid = engine.orders[1]
        self.assertEqual((old_bid.status, old_bid.remaining), ('canceled', 2))
        self.assertEqual(engine.ledger.position, 1)
        self.assertEqual(engine.ledger.fills[0].ts, 4)
        engine.assert_invariants()

    def test_external_trade_wins_cancel_ack_tie(self):
        engine = Engine(config=Config(queue_ahead=0, cancel_latency=3))
        engine.run([Event(0, 0, 'book', bid=98, ask=102),
                    Event(3, 1, 'book', bid=99, ask=103),
                    Event(6, 2, 'trade', price=97, qty=1, side=-1)])
        self.assertEqual(engine.ledger.position, 1)
        self.assertEqual(engine.orders[1].status, 'canceled')

    def test_marketable_at_ack_order_rejected_without_maker_fill(self):
        engine = Engine(config=Config(ack_latency=2, cancel_latency=10, queue_ahead=0))
        engine.run([Event(0, 0, 'book', bid=98, ask=102),
                    Event(1, 1, 'book', bid=93, ask=97),
                    Event(3, 2, 'trade', price=96, qty=10, side=-1)])
        self.assertEqual(engine.orders[1].status, 'rejected')
        self.assertFalse(any(f.oid == 1 for f in engine.ledger.fills))
        engine.assert_invariants()

    def test_trade_at_ack_time_cannot_fill_unacknowledged_order(self):
        engine = Engine(config=Config(queue_ahead=0))
        engine.run([Event(0, 0, 'book', bid=98, ask=102),
                    Event(2, 1, 'trade', price=97, qty=10, side=-1)])
        self.assertEqual(engine.ledger.fills, [])

    def test_touch_is_not_a_fill_and_queue_volume_is_consumed(self):
        engine = Engine(config=Config(queue_ahead=2))
        engine.run([Event(0, 0, 'book', bid=98, ask=102),
                    Event(3, 1, 'trade', price=98, qty=10, side=-1),
                    Event(4, 2, 'trade', price=97, qty=2, side=-1),
                    Event(5, 3, 'trade', price=97, qty=1, side=-1)])
        self.assertEqual(sum(f.qty for f in engine.ledger.fills), 1)

    def test_cancel_before_ack_cannot_resurrect(self):
        engine = Engine(config=Config(ack_latency=8, cancel_latency=1))
        order = engine.submit(1, 98, 3)
        engine.cancel(order)
        engine.run([])
        self.assertEqual(order.status, 'canceled')

    def test_bad_orders_are_suppressed(self):
        engine = Engine()
        for args in [(0, 10, 2), (1, 0, 2), (1, 10, -1), (True, 10, 1), (1.0, 10, 1), (1, 10.5, 1)]:
            self.assertIsNone(engine.submit(*args))
        self.assertEqual(engine.orders, {})

    def test_stale_book_suppression_and_explicit_fresh_recovery(self):
        engine = Engine()
        engine.run([Event(0, 0, 'book', bid=98, ask=102),
                    Event(13, 1, 'timer'), Event(20, 2, 'book', bid=98, ask=102)])
        self.assertEqual(engine.decisions[1], (13, ()))
        self.assertTrue(engine.decisions[2][1])
        self.assertTrue(any(o.status == 'live' for o in engine.orders.values()))

    def test_long_quiet_gap_timer_cancels_but_keeps_exposure_until_ack(self):
        class ObservedEngine(Engine):
            def __init__(self):
                super().__init__(config=Config(cancel_latency=3))
                self.snapshots = []

            def assert_invariants(self):
                super().assert_invariants()
                self.snapshots.append((self.now, self.exposure(1), self.exposure(-1),
                                       sum(o.canceling and o.status == 'live' for o in self.orders.values())))

        engine = ObservedEngine().run([Event(0, 0, 'book', bid=98, ask=102),
                                       Event(100, 1, 'timer'), Event(101, 2, 'timer')])
        self.assertEqual(engine.decisions[1:], [(100, ()), (101, ())])
        self.assertIn((100, 3, 3, 2), engine.snapshots)
        self.assertIn((101, 3, 3, 2), engine.snapshots)
        self.assertEqual(engine.snapshots[-1], (103, 0, 0, 0))
        self.assertTrue(all(o.status == 'canceled' for o in engine.orders.values()))

    def test_same_timestamp_trade_burst_stable_sequence_and_volume_bound(self):
        config = Config(size=5, limit=5, queue_ahead=2)
        trades = [Event(3, 10, 'trade', price=97, qty=1, side=-1),
                  Event(3, 11, 'trade', price=97, qty=2, side=-1),
                  Event(3, 12, 'trade', price=97, qty=10, side=-1)]
        feed = [Event(0, 0, 'book', bid=98, ask=102)] + trades
        a = Engine(config=config).run(feed)
        b = Engine(config=config).run(list(reversed(feed)))
        self.assertEqual(a.ledger.fills, b.ledger.fills)
        self.assertEqual([f.fid for f in a.ledger.fills], ['11:1', '12:1'])
        self.assertEqual([f.qty for f in a.ledger.fills], [1, 4])
        self.assertEqual(a.ledger.position, config.limit)
        self.assertLessEqual(sum(f.qty for f in a.ledger.fills), sum(t.qty for t in trades))
        for trade in trades:
            self.assertLessEqual(sum(f.qty for f in a.ledger.fills if f.fid.startswith(str(trade.seq) + ':')), trade.qty)
        a.assert_invariants()

    def test_older_source_snapshot_cannot_replace_current_book(self):
        engine = Engine()
        engine.run([Event(10, 0, 'book', bid=98, ask=102),
                    Event(11, 1, 'book', bid=1, ask=3, source_ts=5)])
        self.assertEqual((engine.bid, engine.ask, engine.book_ts), (98, 102, 10))


class ReplayTests(unittest.TestCase):
    def test_seed_reproducibility_and_all_policy_scenarios(self):
        for scenario in SCENARIOS:
            feed = generate(11, scenario, 70)
            self.assertEqual(feed, generate(11, scenario, 70))
            for policy in POLICIES:
                with self.subTest(scenario=scenario, policy=policy):
                    a, b = Engine(policy).run(feed), Engine(policy).run(feed)
                    self.assertEqual(a.decisions, b.decisions)
                    self.assertEqual(a.ledger.fills, b.ledger.fills)
                    self.assertEqual(a.equity, b.equity)
                    a.assert_invariants()

    def test_wide_scenario_trade_sides_match_observed_book(self):
        for seed in (1, 17, 103):
            book = None
            for event in generate(seed, 'wide', 100):
                if event.kind == 'book':
                    book = event
                    self.assertEqual(book.ask - book.bid, 16)
                elif event.kind == 'trade':
                    self.assertIsNotNone(book)
                    if event.side == 1:
                        self.assertGreaterEqual(event.price, book.ask)
                        self.assertLessEqual(event.price, book.ask + 4)
                    else:
                        self.assertLessEqual(event.price, book.bid)
                        self.assertGreaterEqual(event.price, book.bid - 4)

    def test_future_changes_cannot_affect_prior_decisions(self):
        feed = generate(23, 'informed', 45)
        boundary = 95
        prefix = [e for e in feed if e.ts <= boundary]
        future = [Event(150, 10000, 'book', bid=500, ask=502), Event(170, 10001, 'trade', price=480, qty=100, side=-1)]
        for policy in POLICIES:
            a = Engine(policy).run(feed)
            b = Engine(policy).run(prefix + future)
            self.assertEqual([d for d in a.decisions if d[0] <= boundary], [d for d in b.decisions if d[0] <= boundary])

    def test_duplicate_events_are_idempotent(self):
        feed = generate(1, steps=30)
        a = Engine().run(feed)
        b = Engine().run(feed + feed)
        self.assertEqual(a.decisions, b.decisions)
        self.assertEqual(a.ledger.fills, b.ledger.fills)

    def test_conflicting_duplicate_sequence_rejected(self):
        with self.assertRaises(ValueError):
            Engine().run([Event(0, 1, 'book', bid=98, ask=102), Event(1, 1, 'timer')])

    def test_input_order_does_not_change_stable_replay(self):
        feed = generate(3, steps=30)
        self.assertEqual(Engine().run(feed).decisions, Engine().run(list(reversed(feed))).decisions)

    def test_rejected_batch_does_not_poison_retry(self):
        engine = Engine()
        valid = Event(0, 0, 'book', bid=99, ask=101)
        with self.assertRaises(ValueError):
            engine.run([valid, Event(1, 1, 'book', bid=101, ask=99)])
        self.assertEqual(engine.seen_events, {})
        self.assertEqual(engine.queue, [])
        engine.run([valid])
        self.assertEqual((engine.bid, engine.ask), (99, 101))
        self.assertEqual(len(engine.decisions), 1)

    def test_incremental_replay_rejects_time_reversal(self):
        engine = Engine().run([Event(100, 0, 'book', bid=98, ask=102)])
        prior = (engine.now, engine.bid, engine.ask, dict(engine.seen_events))
        with self.assertRaises(ValueError):
            engine.run([Event(10, 1, 'book', bid=1, ask=3)])
        self.assertEqual((engine.now, engine.bid, engine.ask, engine.seen_events), prior)

    def test_malformed_events_fail_without_accounting(self):
        bad = [Event(-1, 0, 'timer'), Event(0, 0, 'unknown'), Event(0, 0, 'book', bid=5, ask=5),
               Event(0, 0, 'trade', price=10, qty=0, side=1), Event(0, 0, 'trade', price=10, qty=1, side=0),
               Event(0, 0, 'book', bid=True, ask=5), Event(0, 0, 'book', bid=1, ask=5, source_ts=1)]
        for event in bad:
            engine = Engine()
            with self.subTest(event=event), self.assertRaises(ValueError):
                engine.run([event])
            self.assertEqual(engine.ledger.cash, 0)
            self.assertEqual(engine.orders, {})

    def test_jsonl_round_trip_and_schema_rejection(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'feed.jsonl'
            events = generate(1, steps=2)
            path.write_text(''.join(json.dumps(vars(e)) + '\n' for e in events))
            self.assertEqual(read_jsonl(path), events)
            path.write_text('{"ts":0,"seq":0,"kind":"timer","unsupported":1}\n')
            with self.assertRaises(TypeError):
                read_jsonl(path)


class StrategyTests(unittest.TestCase):
    def test_fixed_inventory_and_directional_toxicity(self):
        state = State(0, 98, 102, 2, 0.0, 1.0, True)
        fixed = quotes('fixed', state, Config())
        inventory = quotes('inventory', state, Config())
        toxic = quotes('toxicity', state, Config())
        self.assertEqual(fixed, [(1, 98, 3), (-1, 102, 3)])
        self.assertLess(inventory[0][1], fixed[0][1])
        self.assertGreater(toxic[1][1], inventory[1][1])
        self.assertLess(toxic[1][2], inventory[1][2])

    def test_invalid_config_is_rejected(self):
        for args in [dict(limit=0), dict(size=-1), dict(ack_latency=0.5), dict(fee_bps=True)]:
            with self.assertRaises(ValueError):
                Config(**args)

    def test_stale_state_produces_no_quotes(self):
        for policy in POLICIES:
            self.assertEqual(quotes(policy, State(0, 98, 102, 0, 0, 0, False), Config()), [])


if __name__ == '__main__':
    unittest.main()
