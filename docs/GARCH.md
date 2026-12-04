# GJR-GARCH experiment and prior-project provenance

The user requested reuse of earlier GARCH work. Local source inspection found `GJRGARCH` in `vcfa/vcfa-platform/quant/vcfa/volatility/gjr_garch.py` and `GJRGarchEngine` in `veyra/Veyra-Volatility-Driven-Portfolio-Management/quant_engine/volatility/gjr_garch.py`. Both fit GJR-GARCH(1,1) through `arch`, scaling decimal returns by 100 for fitting and converting outputs back. The Veyra engine explicitly targets daily returns, requires 252 observations by default, cuts data at an as-of date, and provides an explicit rolling fallback. VCFA supports configured history and horizon.

This project adapts their asymmetric variance recurrence and causal forecasting idea. It does not copy their optimizer/dataframe dependencies, reuse fitted coefficients, fit on evaluation labels, or claim that daily volatility translates to market-making quote horizons. No files from those projects are modified or uploaded.

## Causal online version

`GJRForecast` uses zero-mean **tick changes** from doubled integer mids:

```
h_next = omega + alpha * shock^2 + gamma * I(shock < 0) * shock^2 + beta * h
sigma_next = sqrt(h_next)
```

This is the one-step GJR-GARCH recurrence, not an expected-return signal. See the primary [arch model documentation](https://arch.readthedocs.io/en/stable/univariate/univariate_volatility_modeling.html) and [forecast documentation](https://arch.readthedocs.io/en/stable/univariate/univariate_volatility_forecasting.html).

Parameters were fixed before the new comparison: omega .02 ticks², alpha .08, gamma .08, beta .84; nominal persistence alpha+gamma/2+beta=.96 under symmetric shocks. Initial variance is omega/(1-persistence)=.5 ticks². Experimental variance is capped at25 ticks²; shocks are bounded before floating-point squaring. The cap makes the implemented process a bounded GJR filter rather than an unconstrained fitted econometric model. Constants are in the immutable `GJRParameters` defaults and recorded in evidence metadata; they are independent of `Config` JSON and covered by the source fingerprint.

Only source timestamps aligned to a five-unit grid are eligible. Repeated/older source times and non-grid snapshots are ignored by the filter. Missing grid steps reset initialization and the 20-return warmup. During warmup the same rolling mean absolute mid-change proxy as the toxicity policy is used. All updates consume only accepted, already-received books. Live source timestamps can be delayed; quote freshness still uses the existing stale policy. Real feeds would require a documented causal bar sampler and sampling-horizon calibration before using this grid convention.

The fourth policy `gjr_garch` keeps the toxicity policy's inventory skew, directional flow protection, size, bounded widening, and integer spread rounding. Only its volatility input changes. The comparison changes both estimator scale (mean absolute change versus square-root variance) and recursion; it cannot isolate GARCH persistence alone. Integer quote-width quantization can leave outcomes identical when both signals stay below a tick.

## Run and evaluate

```sh
PYTHONPATH=src python3 -m yubi_mm.cli run --policy gjr_garch --scenario informed --seed 100
make evaluate
PYTHONPATH=src python3 -m yubi_mm.cli bench --policy gjr_garch --output artifacts/benchmark-garch
```

The original three policies remain available and the default remains `toxicity`. Baseline/stress results are regenerated with all four policies and paired GARCH-minus-fixed/inventory/toxicity differences. Development seeds1–2 and the previous held-out100–107 and stress200–203 are reused for a direct comparison. Because those datasets informed this follow-up research question, these are exploratory reused evaluation seeds; no fresh-confirmatory advantage is claimed. No parameter search was performed. A subsequent strategy selection needs new untouched seeds or official data.

Full results, lost fills, drawdown, signed markouts and paired exploratory intervals appear in `artifacts/heldout/evaluation.json`; measured timing for the fourth policy is in `artifacts/benchmark-garch/benchmark.json`. Do not adopt GARCH merely because it relates to the previous project: the observed trade-off and the actual venue's sampling horizon should determine its use.

## Measured outcome

Across eight reused evaluation seeds, informed-flow GJR mean P&L is −119.386725 ticks versus −118.8591625 for toxicity: paired difference −0.5275625, exploratory 95% interval [−16.9230431, 15.8679181]. Its mean drawdown is170.91375 versus166.3438875 ticks, and filled quantity129.25 versus127.75 lots. Other five scenarios have identical economics under integer rounding. Development's positive informed-flow difference did not persist; no performance advantage is established and the default is unchanged. Stress results are in the final JSON and are descriptive, without a small-sample confidence claim.

GJR replay timing (same documented machine/scope):

| Scale | External / all events | Wall seconds | p50 / p95 / p99 (µs) | External events/s |
|---|---:|---:|---:|---:|
| 1× | 900 / 1656 | 0.118621 | 61.438 / 162.636 / 214.715 | 7587 |
| 10× | 9000 / 16455 | 9.943049 | 523.459 / 1413.504 / 1830.017 | 905 |

Full-history invariant reconciliation remains the profiled hotspot. Baseline and GJR timings are single runs on a shared host; their difference does not establish relative estimator speed.
