# Engine performance improvement

The assessment does **not require a webpage**. Its “User Interface Design wherever applicable” requirement can be met by the CLI. A read-only replay dashboard could help demonstrate inventory, order state and P&L during the defense; it would not establish strategy profitability or substitute for invariant/benchmark evidence. No website or frontend dependency was added.

## Scope

Branch: `research/engine-performance`, based on main `6da130db40ec411e8b144e591b65a022630d7ce4`. This is an opt-in research implementation in `scripts/optimized_engine.py`. Package `src/`, trading policies, execution/fees/risk limits, `SUBMISSION.md` and official `artifacts/` are unchanged. The existing CLI remains the behavioral oracle. Main was not merged or pushed by this improvement pass.

## Implementation

- Index pending/live orders separately from retained historical order records. Routine quote generation, matching and cross checks scan active orders rather than all old orders.
- Track reserved buy/sell lots through submission, successful fills, cancellation and rejection. Pending cancellation retains residual risk.
- Maintain independent expected cash, inventory, fee and fill-count totals from accepted fills. Validate these and live risk ceilings/self-crossing on every event. Duplicate/overfill/fee validation still uses the original ledger.
- Preserve exact feature arithmetic, quote function, order-price priority, queue depletion and core event ordering. The original synchronous writer and validation/replay queue are reused.
- Run full historical reconciliation every **1,024 checks** and at completion; `audit_full()` is available explicitly. Current-state checks still run every event, but historical log tampering can be detected later. This is a documented verification-cadence change, not identical historical-audit semantics.

## Measured results

Final measurements use exact code commit `028c3349ea95d5affc8a0e00a6df71778684a7f5`. Machine: macOS 26.5.2 arm64, Python 3.14.6, 8 logical CPUs. Toxicity policy, informed scenario, seed 701, unchanged `Config()` with audit interval 1024. Three repeats alternate baseline/optimized order; shared host, default garbage collection, no warmup. The initial benchmark is retained separately and uses the same source hashes; the final repeat binds results to committed code.

| External events | Baseline median seconds [min,max] | Optimized median seconds [min,max] | Ratio of medians |
|---|---:|---:|---:|
| 900 | 0.120168 [0.119408,0.121605] | 0.015350 [0.015174,0.018132] | 7.83× |
| 9,000 | 9.746070 [9.734766,9.795819] | 0.165591 [0.162729,0.177505] | 58.86× |

Median of individual-run event-latency quantiles (µs):

| Events | Engine | p50 | p95 | p99 | External events/s (median wall) | Full historical audits/run |
|---|---|---:|---:|---:|---:|---:|
| 900 | baseline | 61.667 | 169.175 | 225.531 | 7490 | 1653 |
| 900 | optimized | 11.292 | 16.125 | 21.787 | 58633 | 2 |
| 9,000 | baseline | 519.667 | 1379.089 | 1798.761 | 923 | 16380 |
| 9,000 | optimized | 11.750 | 17.916 | 22.592 | 54351 | 16 |

Optimized-only 100× run: 90,000 external/164,593 total events in 2.278144 s; 161 full audits passed. There was no 100× baseline replay, so no 100× parity/speedup claim. The separate 10× profile's largest project self-time is `_decide` in `scripts/optimized_engine.py` (0.112 s own/0.328 s cumulative).

## What the comparison establishes

All six repeated benchmark pairs match **exactly** in decisions, fills/IDs, all orders including residual quantities/status/queue, cash, inventory, fees, equity path, accepted mids/features and economic metrics. Fill/component hashes and individual timing records are preserved. Speed is not extra profit: the optimized engine produces the same trading results.

Wall timing includes validation, initial heap loading, replay, periodic audits and completion audit; it excludes feed generation, engine construction, metrics, comparison hashes, profiling and I/O. Event quantiles include periodic audits but **exclude** the final completion audit. Because full historical checks occur on about 0.1% of events, p99 can miss those rare spikes; no maximum/worst-case latency bound is established. Three repeats support descriptive timing dispersion, not a calibrated speedup confidence interval or a cross-machine claim.

The active hot path no longer depends on all terminal orders. Fixed-interval full reconciliation still gives approximately O(N²/1024) historical audit work as histories grow, plus an O(N) completion audit. History storage remains O(N). The 100× sample is already superlinear relative to 10×; this is a measured improvement over the tested range, not a universal linear-scaling claim.

## Tests and audit

**94 tests pass**, including the prior 76 plus 18 new optimization/CLI tests. New parity coverage includes 144 combinations of four policies, six scenarios, three configs and two seeds; all three sizing modes also match the original research harness. Tests cover partial/duplicate/overfill accounting, pending-cancel risk, ack/cancel/fill races, stale/gap/duplicate input, exact quote prices, direct state corruption, periodic historical corruption detection and CLI results.

The primary Codex session implemented/integrated. Requested inherited-model agents wrote tests, benchmarks and read-only review. Tools used: terminal/Python/Make/Git, patching and collaboration. An initial AI-written smoke assertion compared the Ledger and subclass directly; dataclass equality rejects different classes even with identical fields. Diagnosis showed all economic fields matched; comparison was corrected to explicit fields. No engine parity defect was fabricated from that test error. Review explicitly identified the historical-audit cadence, final-audit timing and residual complexity limitations above.

## Run and reproduce

From this worktree:

```sh
make run-optimized
python3 scripts/run_optimized.py --policy toxicity --scenario informed --seed 701 --steps 3000
python3 scripts/benchmark_engine_performance.py --runs 3 --include-100x --output research_artifacts/engine-performance-reproduction
```

Use a new output directory for each reproduction. `--audit-interval 1` enables a full historical audit on every event for diagnostic parity work; the measured speedups use 1024. No official venue adapter or live-profitability claim is added.

Evidence: [final results](../research_artifacts/engine-performance/results.json), [raw pairs](../research_artifacts/engine-performance/raw.json), [CSV](../research_artifacts/engine-performance/summary.csv), [profile](../research_artifacts/engine-performance/optimized_10x_profile.txt), [initial benchmark](../research_artifacts/engine-performance-initial/results.json), [independent audit](../research_artifacts/engine-performance/independent_audit.json).

Recommendation: keep this opt-in until the less-frequent full historical audit policy is accepted for the intended environment. It is appropriate for continued validation under the documented single-writer ownership model. Preserve the existing frozen submission while deciding promotion and deadline eligibility.
