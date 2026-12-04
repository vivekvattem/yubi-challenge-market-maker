# Regime-aware inventory sizing: fresh-seed evidence

**Retain fixed spread as the baseline; keep the gate experimental.** Selective tapering recovered P&L lost by always-on tapering, but underperformed fixed spread on fresh seeds and failed the preregistered promotion criteria. These are conditional synthetic results, not a live trading edge.

## Design and preregistration

Started from `origin/research/quote-sizing` (`e0d52c0`), after reading its [script](../scripts/research_quote_sizing.py) and [report](QUOTE_SIZING_RESEARCH.md). Fixed, always-on taper and gated taper share fixed-spread pricing, risk caps, fees, latency and execution rules. Each triple receives the same immutable feed; hashes verify identity. Different quantities can alter subsequent inventory and fill timing; pricing logic stays identical.

Gate: last 20 trades, minimum 8, absolute signed-volume imbalance ≥0.65, and ≥80% of signs agreeing with that direction. Taper only when `side × position > 0` and `side × flow_direction < 0`. Strong persistence thresholds were chosen a priori, without a search. Reductions are new **quote proposals**, not instant live-order resizing. No scenario name or generator label enters the engine.

The [protocol](REGIME_AWARE_SIZING_PROTOCOL.md) and [settings](../configs/research/regime_sizing_protocol.json) were frozen in `e547d1e` before evaluation; evaluator/tests were committed in `92b16783b52b2670ea8d33c31f126bb33da79f4e` before final seeds. Development 900–911: 756 runs; no tuning followed. Final 1200–1231: 2,016 runs, 300 steps each, six existing scenarios plus a randomized sweep, and default/higher-fee/slower-ack profiles. Sweep onset 30–80, duration 35–90 and direction ±1 are independently drawn, unrelated to gate settings. Offline labels never reach the strategy.

## Fresh-seed P&L

Units: ticks after fees. Each seed's delta averages equally across 21 scenario/profile cells; paired 95% Student-t intervals use **32 seed blocks**, not 672 supposedly independent cells. Profiles share feeds. Intervals are exploratory, without multiple-comparison correction.

| Comparison | Mean difference [95% CI] | Wins / losses / ties |
|---|---:|---:|
| gated-minus-always | +16.516 [+4.994, +28.037] | 22 / 10 / 0 |
| gated-minus-fixed | -1.379 [-2.662, -0.097] | 10 / 22 / 0 |
| always-minus-fixed | -17.895 [-29.716, -6.074] | 11 / 21 / 0 |

Excluding **both** sweeps, gated-minus-fixed is -1.552 [-2.939, -0.164], with 12/15/5 wins/losses/ties. All seven leave-one-scenario-out mean deltas against fixed remain negative. The loss is not attributable solely to a single sweep scenario.

Per scenario, averaged within seed across the three profiles:

| Scenario | Gated − fixed [95% CI] | Gated − always [95% CI] | G−F wins/losses/ties |
|---|---:|---:|---:|
| normal | -0.031 [-0.095, +0.032] | +13.895 [-6.382, +34.172] | 0/1/31 |
| informed | -7.611 [-14.538, -0.685] | +29.261 [+5.819, +52.703] | 11/15/6 |
| sweep | +0.146 [-3.867, +4.159] | -1.355 [-4.969, +2.259] | 17/15/0 |
| wide | +0.185 [-0.201, +0.572] | +22.036 [-0.500, +44.571] | 3/1/28 |
| stale | +0.022 [-0.023, +0.066] | +4.130 [-14.017, +22.277] | 1/0/31 |
| race | -0.323 [-0.904, +0.258] | +23.145 [+1.227, +45.062] | 0/2/30 |
| randomized_sweep | -2.043 [-5.532, +1.446] | +24.497 [+10.730, +38.264] | 16/12/4 |

Profile-level sensitivity, averaging all seven scenarios within each seed:

| Profile | Gated − fixed [95% CI] | Gated − always [95% CI] |
|---|---:|---:|
| default | -2.113 [-3.728, -0.498] | +14.508 [+2.816, +26.201] |
| higher_fees | -2.054 [-3.656, -0.451] | +12.409 [+0.783, +24.034] |
| slower_acks | +0.029 [-1.349, +1.407] | +22.630 [+9.058, +36.202] |

## Risk, fills, markouts and activation

Descriptive means across equal-length test runs (peak inventory is the mean of per-run peaks, not a portfolio aggregate). Full per-scenario/profile/side values are in [summary.csv](../research_artifacts/regime-aware-sizing/test/summary.csv).

| Policy | Net P&L | Worst drawdown | Peak lots | Filled lots |
|---|---:|---:|---:|---:|
| fixed | 341.655 | 193.415 | 19.729 | 264.823 |
| always | 323.760 | 165.252 | 18.176 | 253.429 |
| gated | 340.276 | 192.553 | 19.729 | 264.576 |

Signed markouts: side × (future mid − fill price), fee-exclusive, quantity-weighted across fills; unavailable tails censored. Pooled values describe different selected fills, not a matched-fill causal effect.

| Policy | Buy 5 | Buy 20 | Sell 5 | Sell 20 |
|---|---:|---:|---:|---:|
| fixed | 1.751 | 1.574 | 1.756 | 1.549 |
| always | 1.754 | 1.577 | 1.757 | 1.552 |
| gated | 1.752 | 1.573 | 1.757 | 1.551 |

Gate monitoring and actual smaller **proposals**:

| Scenario | Flow signal / all decisions | Reduced proposals / proposed quotes |
|---|---:|---:|
| normal | 0.23% | 0.07% |
| informed | 7.42% | 2.33% |
| sweep | 70.86% | 35.41% |
| wide | 0.23% | 0.10% |
| stale | 0.23% | 0.06% |
| race | 0.23% | 0.10% |
| randomized_sweep | 20.81% | 10.27% |

## Frozen candidate criteria

Only beats-always and safety pass. Beats-fixed and non-sweep/leave-one-out criteria fail. Sweep drawdown protection exists, but retaining ≥25% of always-on protection was required in **every** sweep/profile cell:

| Profile | Sweep variant | Fixed DD − gated DD | Retained protection | Pass ≥25% |
|---|---|---:|---:|---|
| default | sweep | 2.696 | 27.6042% | yes |
| default | randomized_sweep | 3.672 | 24.9955% | no |
| higher_fees | sweep | 2.758 | 27.8068% | yes |
| higher_fees | randomized_sweep | 3.570 | 24.5662% | no |
| slower_acks | sweep | 3.480 | 39.2624% | yes |
| slower_acks | randomized_sweep | 2.847 | 33.5736% | yes |

The default randomized-sweep retention is 24.9955%, strictly below 25%; it is not rounded into a pass. Higher-fee randomized sweep also fails. All baseline-protection denominators are positive. Thus the gate recovers much of the always-on opportunity cost and retains **some** protection, but does not establish incremental profitability versus fixed. No settings were changed after final results.

## Tests, provenance and limits

**76 tests pass**, including warmup, balanced flow, independent volume/sign thresholds, persistent buys/sells, reversal, unchanged quote prices, exact reproduction of the predecessor taper, future perturbation causality, deterministic randomized feeds and all existing accounting/race invariants. Zero breaches were detected in all 2,772 development+test runs. Final replay/analysis took 241.355 seconds (including tests; excluding result serialization). This is research workload timing, not per-event latency or the README sample benchmark.

After final evaluation, standalone `pytest -q` initially failed collection because the inherited pytest path included only `src`, while the research tests import `scripts`. Adding the repository root to the research branch's pytest path corrected discovery; all 76 pytest tests then passed in 1.94s. This test-harness correction did not change the evaluated algorithm, core, parameters or protocol, so no final-seed simulation was rerun.

The main session implemented/integrated; inherited Codex agents wrote targeted tests/evaluator and performed read-only methodology review. Actual tools were terminal/Python/Make/Git, patching and collaboration tools. A Boolean-threshold validation omission was corrected before freeze and tested. There is no runtime LLM or API. [Independent audit](../research_artifacts/regime-aware-sizing/test/independent_audit.json) recomputes all 36 seed-block intervals and checks paired feeds, markout quantities, hashes and unchanged official files.

Results depend on this conservative synthetic fill model, the equal scenario/profile weighting, gate thresholds and finite horizon. Trade-count persistence is not a calibrated toxicity probability; sampled gates can retain signals during quiet periods. Exogenous tape, queue assumptions, absent market impact and unchanged simulator families limit generalization. Confidence intervals describe seed variability conditional on this experiment. A live trading edge is not established.

## Files and reproduction

- [Raw paired test rows](../research_artifacts/regime-aware-sizing/test/raw.json), [full contrasts/criteria](../research_artifacts/regime-aware-sizing/test/results.json), [per-cell contrasts](../research_artifacts/regime-aware-sizing/test/paired_cells.csv), [seed blocks](../research_artifacts/regime-aware-sizing/test/seed_blocks.csv), [test log](../research_artifacts/regime-aware-sizing/test/tests.txt).
- [Development results](../research_artifacts/regime-aware-sizing/development/results.json); both passes record matching algorithm/core/parameter/protocol hashes.
- Branch: `research/regime-aware-sizing`. Official submission/main `88fcff7421da062d6a0815430f260250f2f5fb69`, `SUBMISSION.md`, `src/` and official `artifacts/` remain unchanged. No push or merge.

From the research worktree, standard-library Python 3.11+:

```sh
make test
PYTHONPATH=src python3 scripts/research_regime_sizing.py --split development --output research_artifacts/regime-aware-sizing/reproduce-development
PYTHONPATH=src python3 scripts/research_regime_sizing.py --split test --output research_artifacts/regime-aware-sizing/reproduce-test
```

Choose a new output directory for each replication. The runner rejects an already-started/completed destination; it does not globally prevent running elsewhere. Keep final seeds reserved for validation, not subsequent tuning.
