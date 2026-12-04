# Regime-aware sizing: protocol frozen before test evaluation

Research branch `research/regime-aware-sizing` starts at `origin/research/quote-sizing` (`e0d52c0c43f815320a61d0b5f2f4eac40d2483d9`). Main and submission `88fcff7421da062d6a0815430f260250f2f5fb69` remain intact. The predecessor script/report were read first. The new experiment does not edit core strategy, execution, risk, accounting, official report or official artifacts.

## Mechanism and fixed comparison

All three policies propose **fixed-spread prices** and use identical feed, risk, fees, queue and order lifecycle parameters. Fixed uses full size; always applies the predecessor taper; gated applies that same taper only when `side * position > 0` and `side * observed_flow_direction < 0`. With positive aggressor flow, sells are exposed; with negative flow, buys are exposed. At zero inventory neither side is tapered. This definition matches the previous experiment: an opposing fill can cross zero, so it is not a guarantee that every absolute-inventory-increasing fill is tapered.

The gate is a trailing **trade-count** window, not a time window. It consumes signed public trade lots already processed. After at least 8 prints in a window of 20, require absolute signed volume / total volume >= .65 and at least .80 of trade signs agreeing with the signed-volume direction. The first condition implies >=82.5% of observed volume in one direction; the second rejects a single large print among balanced signs. These simple thresholds were selected a priori to demand strong persistence while permitting early detection; no threshold grid search or trained classifier is used. Development seeds are 900–911 only. No final-seed observation may change these thresholds or criteria.

Quotes and reductions are **proposals**, not immediate reductions of live order size. Existing quantities remain until normal fills/cancel acknowledgments. Risk stays reserved during cancellation. A scoped quote substitution follows the predecessor harness and runs synchronously; it is not thread safe. The strategy never receives scenario identifiers or generator labels. Gate signals may persist across quiet periods; stale book suppression remains authoritative.

## Data and profiles

Versioned `configs/research/regime_sizing_protocol.json` is the machine-readable frozen protocol. All runs use 300 steps and markout horizons5/20 synthetic units. Development:900–911 (12 seeds). Final:1200–1231 (32 fresh seeds, selected before evaluation). All seeds run all seven scenarios and three profiles, with one immutable event stream shared by each three-policy comparison.

Six scenarios are unchanged: normal, informed, sweep, wide, stale, race. The new `randomized_sweep` draws onset uniformly30–80, duration35–90, direction equiprobable±1, and active quantity10–20 from an independent seeded RNG before any strategy runs. Active flow adds a simple signed drift to the mid random walk. Labels remain evaluator-only. The generator never reads gate thresholds, position or policy. This is a synthetic stress variant, not a calibrated venue model.

Profiles: default fee1bps/ack2/cancel3; higher fees3bps with same latency; slower acknowledgments ack4/cancel6 with fee1bps. Other Config fields match the frozen simulator defaults.

## Analysis and candidate criteria

Raw rows retain per-seed P&L, drawdown, inventory, filled/submitted lots, fees, side-specific signed quantity-weighted markouts with tail censoring, gate signal/proposal activation counts and breaches. Compare gated-minus-always, gated-minus-fixed and always-minus-fixed. Per-cell means, paired differences, wins/ties/losses and 95% Student-t intervals are descriptive/exploratory, without multiplicity adjustment.

For primary aggregates, first average paired differences equally across the 21 scenario/profile cells **within each seed**; infer across32 seed blocks (df31, critical2.039513446). Do not count scenarios/profiles as independent replications. A candidate must satisfy **all** frozen conditions:

1. Lower95% bound of aggregate gated-minus-always P&L >0, and >=20/32 seed blocks positive.
2. Lower95% bound of aggregate gated-minus-fixed P&L >0, and >=20/32 seed blocks positive.
3. Excluding **both** sweep variants, lower95% bound of aggregate gated-minus-fixed >0; each leave-one-scenario-out aggregate mean against fixed must also be positive. Non-sweep gated-minus-always is reported but is not an additional selection criterion.
4. For each of the two sweep variants, **separately in each profile**, `(meanDD_fixed - meanDD_gated)/(meanDD_fixed - meanDD_always) >= .25`, with both numerator and denominator positive. If always-on protection is not established, retention fails rather than being divided by zero or passed automatically.
5. Zero detected risk breaches; existing and targeted invariant/causality tests pass.

Failures retain fixed as baseline and the gate as experimental. No threshold retuning, seed replacement, scenario omission or live-edge claim follows final results. The combined criteria are deliberately stronger than a favorable sweep point estimate. Testing a new synthetic variant still cannot establish a live edge.
