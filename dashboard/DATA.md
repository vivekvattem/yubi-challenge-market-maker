# Recorded replay data

This dashboard is a static, read-only viewer of recorded Python engine replays. JavaScript moves through the recordings; it does not simulate an exchange, run strategies, call a trading API, or trade. The exporter uses the original synchronous `yubi_mm.engine.Engine` and observes it through a subclass. Every exported scenario/policy trace is compared against a separate untouched Engine run: decisions, fills, order state, ledger, equity path, and economic metrics must match exactly.

Regenerate from the repository root:

```sh
python3 scripts/export_dashboard_data.py
```

The defaults are synthetic seed 701, 180 generator steps and 540 external-event frames in each of six scenarios, shared by four policies. Optional `--seed`, `--steps`, and `--output` support small deterministic test exports. No dependencies beyond the Python standard library are required. Timing-derived metrics, export dates and machine clocks are excluded from JSON. Identical source, commit availability and parameters produce identical bytes. `sourceCommit` records the checkout commit, or explicit `null` when Git or checkout metadata is unavailable (for example, the slim container or a source archive); it never substitutes an unrelated stored commit. `sourceSha256` identifies the core Python files using the evaluation layer's digest convention. `exporterSha256` identifies the recording script. Per-scenario SHA-256 values cover the exact payload bytes; `feedSha256` covers canonical original event records.

`manifest.json` declares the schema, configuration, policies, scenarios and evaluation source. Each scenario file has a shared `events` array and a `strategies` object. Frames use matching array indexes across every strategy and event; snapshots occur after that external event's quote decision. Acknowledgments and cancellations still execute in the Python event queue but have no separate viewer frames; their effects appear at the next external event. The engine drains remaining acknowledgments at replay completion. `final` metrics include that complete run.

Prices and P&L are ticks; sizes and inventory are lots; timestamps are synthetic units. Cash and fees are exported in ticks after the core's integer accounting and fee rounding. Trade sign is the aggressor's direction (+1 buy, −1 sell); fill sign is the strategy's direction (+1 buy, −1 sell). `fresh` uses the accepted book's source timestamp and the configured staleness bound.

Frame fields:

- `pos`, `cashTicks`, `pnl`, `feesTicks`, `fillCount`, `filledLots` describe accounting at that snapshot. P&L marks inventory to the accepted book midpoint, after fees; it does not assume liquidation.
- `quotes` contains desired `[side, price, quantity]` decisions. Risk, outstanding orders and latency can prevent submission or acceptance. These are distinct from resting orders.
- `orders` contains outstanding pending/live `[id, side, price, remaining, status, canceling]` entries. Canceled, rejected and fully filled orders disappear; cancellation requests retain exposure until acknowledged.
- `newFills` contains `[side, price, quantity, feeTicks]` entries from the current external event. `buyExposure` and `sellExposure` include pending and canceling outstanding quantity.

The evaluation table in the manifest is separate evidence: eight seeds 100–107, 300 steps each, copied from the existing versioned `artifacts/heldout/evaluation.json`. Its summary and paired net-P&L differences are not recomputed from the selected 701/180-step viewer replay. Intervals are exploratory paired Student-t intervals across eight seed runs, with no multiplicity adjustment. These seeds were reused for the later GJR-GARCH experiment; they are not fresh out-of-sample validation for that fourth policy. Synthetic results establish behavior only under the local simulator's assumptions, not live profitability or official venue compatibility.
