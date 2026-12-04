# Architecture and simulation contract

## State and event sequence

`adapter.read_jsonl` validates local events. `scenarios.generate` builds a feed independent of strategy. `Engine.run` validates/deduplicates the entire batch transactionally, then uses a heap ordered by `(timestamp, priority, stable sequence)`. All external events (priority 0) precede internal acknowledgments (priority 1) at a tie. External ties use source sequence, internal ties use scheduling sequence. This is a local convention, not claimed venue semantics. Input order does not override sequence.

A single synchronous writer owns market state, orders and ledger. Pending acknowledgment → live → filled or canceled; pending → rejected on stale or marketable acknowledgment. Cancel is an independent flag: a live canceling order can fill until cancellation acknowledgment. Cancel may win before a later new-order acknowledgment, which then cannot resurrect the order. Quantities persist after partial fills; cancellation releases only the residual. Replacements wait until no pending/live order remains on that side. Opposite pending replacements are included in cross checks. There is no optimistic replacement, hidden concurrency, LLM call or asynchronous ledger writer.

For a buy, worst-case inventory is `position + all remaining buy exposure`; for a sell it is `position - all remaining sell exposure`. Both must be within the position limit independently. Pending cancels retain full residual exposure. Unsafe proposals are clipped to available room or suppressed. Internal checks reconcile position/cash against every historical fill, verify remaining quantities and prevent self-crossing. A breached invariant aborts replay; successful reports with zero breaches mean no detected breach, not recovery from one.

## Units, fees and fills

All event timestamps, prices and quantities are integers. A cash subunit is 1/10000 of a price tick; inventory is integer lots. Notional is `price * lots * 10000`; fee is `ceil(notional * fee_bps / 10000)` per fill. There are no rebates, financing, borrow charges or tick-value currency conversions. MTM uses half-tick book mid exactly in cash subunits. Net P&L includes fees and final marked inventory, without forced liquidation. Drawdown includes initial zero equity.

Acknowledgment checks the latest observed book for freshness and post-only marketability. Already-live orders can become stale or exposed while cancel is in flight. A public aggressor trade must **strictly trade through** a live quote; touch alone never fills. Assumed queue-ahead volume is depleted first. Remaining trade volume is shared in price/time priority across our eligible orders, so it is never reused across our fills. This is a conservative synthetic heuristic, not a calibrated matching engine. Trade prints cannot establish actual queue position, cancellation ahead, hidden liquidity, venue routing or execution probability. No fills occur merely because a quote is posted or a book crosses it. Exogenous public trades are not changed by our participation; impact and venue price discovery are absent.

## Causal features and recovery

The fixed policy centers a constant half-spread on observed mid. Inventory policy uses integer reservation price `floor(mid) - skew * position`. Toxicity adds bounded widening from the rolling mean absolute mid-price change and signed trade-volume imbalance; it reduces quantity and widens the side exposed to recent aggressive flow. These proxies are neither book-level OFI nor a calibrated volatility estimator. Windows contain only observations already processed; generator jump labels never enter the Event schema or strategy State.

Every external event, including a timer, triggers decisions. Quotes suppress and cancellation begins when `now - latest accepted source_ts > stale_after`; a fresh valid source book restores eligibility on the next event. Older source snapshots are ignored. Timers must be emitted by a future adapter even when the feed is silent. We do not automatically drain active orders at the end of replay: residual exposure is reserved and final inventory is marked; future activity is censored. Internal acknowledgments are drained but do not create replacement loops. Feature windows count observations rather than elapsed time, and quotes update on the next external event after cancellation acknowledgment.

## Scaling and adapter boundary

`strategy.quotes` is a pure proposal function; Ledger is independent of I/O. JSONL is a local adapter only. Official schemas must resolve event IDs, units, fees, timestamps, ordering, fill/cancel semantics, position limits and scoring. Add actual sample-message contract tests before claiming compatibility. The present simulator cannot predict a tournament leaderboard or real-market profitability.

Full historical reconciliation on every event intentionally favors auditability. Profiling determines the cost. Active-order indexes and incremental conserved totals are the first proposed optimization, with full reconciliation retained in regression tests or periodic audits. Do not change representation or language without remeasurement.
