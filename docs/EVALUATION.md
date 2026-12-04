# Synthetic evaluation and reproducibility

## Experiment protocol

All results are synthetic and apply only to the specified simulator. No official feed or tournament adapter was supplied. Defaults were hand selected for implementation, not optimized by held-out performance. Development smoke checks use seeds 1–2, then configuration is frozen. Held-out seeds 100–107 run all six scenarios and three policies, each on the same generated feed with identical fees, latency, limits and queue assumptions. Independent stress seeds 200–203 use ack5/cancel10, fee3bps and queue-ahead5. Stress varies environment parameters, not the policy in response to outcomes. There is no classifier or fitted label, and no inference of real-market profitability.

Reproduce recorded experiments:

```sh
PYTHONPATH=src python3 - <<'PY'
from yubi_mm.evaluation import evaluate, benchmark
from yubi_mm.model import Config
evaluate('artifacts/development', seeds=range(1,3), steps=300)
evaluate('artifacts/heldout', seeds=range(100,108), steps=300)
evaluate('artifacts/stress', seeds=range(200,204), steps=300,
         config=Config(ack_latency=5,cancel_latency=10,fee_bps=3,queue_ahead=5))
benchmark('artifacts/benchmark', steps=300)
PY
```

Scenario normal uses random mid changes and aggressors; informed uses directional flow preceding alternating jumps; sweep emphasizes one-sided quantity; wide expands the public spread; stale delays source timestamps; race puts trade prints at cancellation latency. Gap and same-timestamp burst edge cases are separate regression tests. Synthetic jump structure is deliberately simple and does not represent market calibration. The wide tape executes at/beyond displayed touch; order placement never guarantees a fill.

## Measures and uncertainty

P&L is cash plus final inventory at last observed mid after fees, in ticks. Drawdown starts at zero; peak inventory includes all processed events. Fill rate is filled lots / all submitted lots, including later rejected/canceled orders, rather than percent of public trades filled. Suppression counts no-quote decisions due to unavailable/stale books; lost fill opportunities are measured separately by paired filled-lot differences. Successful invariant checks must all pass, otherwise replay aborts.

Markout is `side * (future mid - fill price)` with +1 for buys and -1 for sells. It is quantity weighted, fee exclusive, and reported separately by side and 5/20 synthetic time units. The first received book snapshot at or after target time is used; gaps can extend effective horizon. Unavailable tails are censored with quantities reported. Offline evaluation alone accesses future snapshots. Features cannot access labels or future events; the causality regression perturbs the future and checks earlier decisions.

Paired differences are per-seed toxicity minus baseline. Eight held-out seeds use Student-t 95% intervals (df7); small sample, exploratory, no multiple-comparison correction. Four stress and two development seeds have descriptive differences only, with no calibrated interval. Original per-seed rows, markouts, configuration/source hashes and machine details are in the JSON artifacts.

## Recorded held-out results

300 steps, 900 external events/run; 144 held-out replays. Mean net P&L in ticks:

| Scenario | Fixed | Inventory | Toxicity | Toxicity − inventory (95% CI) | Lost lots vs inventory |
|---|---:|---:|---:|---:|---:|
| normal | 476.52 | 149.76 | 128.28 | -21.48 [-46.96, 4.01] | 37.6 |
| informed | 222.57 | -158.72 | -118.86 | 39.86 [-26.66, 106.38] | 53.2 |
| sweep | 145.31 | 73.48 | 60.99 | -12.49 [-56.89, 31.91] | 38.8 |
| wide | 601.43 | 122.62 | 189.56 | 66.95 [-28.27, 162.16] | 27.1 |
| stale | 260.72 | 90.40 | 69.98 | -20.42 [-39.06, -1.78] | 22.0 |
| race | 805.02 | 249.44 | 247.74 | -1.70 [-30.51, 27.11] | 46.6 |

Toxicity does not establish a general advantage. Fixed spread outperforms both alternatives in mean P&L in all six scenarios under these fill assumptions. Toxicity improves mean over inventory skew in informed/wide, but those intervals include zero. Stale-flow deterioration has an interval below zero. Inventory skew uses an aggressive one-tick-per-lot coefficient; this is a plausible source of opportunity cost and is not retuned after seeing these outcomes.

Quantity-weighted held-out 20-unit markouts pooled over seeds (ticks); B/S are buy/sell:

| Scenario | Inventory B | Inventory S | Toxicity B | Toxicity S |
|---|---:|---:|---:|---:|
| normal | 0.838 | 0.860 | 0.863 | 0.835 |
| informed | -0.728 | -0.275 | -0.150 | -0.275 |
| sweep | -0.294 | 1.983 | 1.246 | 1.228 |
| wide | 1.538 | -0.225 | 0.892 | 0.747 |
| stale | 0.606 | 1.166 | 0.863 | 0.944 |
| race | 0.918 | 0.888 | 0.928 | 1.165 |

## Stress and measured scaling

Four independent stress seeds complete with zero detected invariant breaches. Toxicity mean net P&L (ticks): normal 60.111, informed −135.175, sweep 38.232, wide 186.940, stale 58.104, race 60.111. These are descriptive; no n=4 confidence interval is claimed. See stress JSON for all baselines, sides, tails and drawdowns.

Benchmark machine: macOS 26.5.2, arm64, Python 3.14.6. Workload: informed flow, toxicity policy, seed 701, default config. Wall timing includes validation, heap setup and replay, excludes feed generation and metrics/I/O. Per-event timing covers external **and internal** heap events, handlers, decisions, invariant checks and equity recording; excludes validation/initial heap loading. A separate profiled run is not used for latency quantiles.

| Scale | External / all events | Wall seconds | p50 / p95 / p99 (µs) | External events/s (wall) |
|---|---:|---:|---:|---:|
| 1× | 900 / 1653 | 0.118637 | 61.000 / 159.533 / 211.215 | 7586 |
| 10× | 9000 / 16380 | 10.866271 | 523.062 / 1491.381 / 2330.641 | 828 |

Measured 10× bottleneck: `assert_invariants` in `engine.py`, 5.147s own time and 13.228s cumulative in the separate profile. Full historical order/fill reconciliation and repeated historical order scans produce superlinear scaling. A 10× feed takes roughly 92× wall time here. Remediation: index active orders and maintain incremental conserved totals; retain full reconciliation in tests or periodic audits, then remeasure. Optimization was not applied without a second measured experiment. No hard realtime or production capacity claim is made.

## Reproducibility and rubric limits

Tests check deterministic decisions and accounting, rather than nondeterministic timer values. Evidence records source SHA256 `5cf8ae135cbc89b428fe82507021e5cd89a3bc4ef86e22bd9f6f30929340bc45` and full config hashes. This source fingerprint is not the submitted Git SHA. The 35% invariants rubric is supported by accounting/race/causality tests; 25% engineering by adapter separation, reproducible scripts and profiling; 20% quantitative performance by paired synthetic results including negative outcomes; 20% technical defense by lifecycle assumptions, lost fills, measured limits and the real AI audit. These weights come from the supplied plan and await PDF verification.

The full archive/clean-run timing is recorded separately at final verification. Docker cold pull/build/run remains unverified because the daemon was unavailable. Runtime uses no install or download, and optional full evaluation/benchmarking is outside `make run`.

Repeat final verification with `make verify` after committing intended changes. It validates the evidence fingerprints and report, clones the exact local HEAD, times the sample/test command, verifies clean status, and writes ignored JSON/log/archive/draft artifacts under `artifacts/local-verification/`. These artifacts identify the containing commit outside its tracked documents. Runtime source and experiment configuration were unchanged by the readiness continuation.
