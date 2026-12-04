# Inventory-based quote sizing

Compare a fixed-spread baseline with the same quotes and a size taper on the side that increases absolute inventory. The taper uses current position and the existing risk limit. It uses no future data and leaves price selection, exchange behavior, accounting, and hard caps unchanged.

**Protocol.** Six existing synthetic scenarios, 300 steps each, and 12 previously unused seeds (900–911). For each seed both policies see the same events. Default uses `Config()`. Higher fees changes 1 to 3 bps. Slower acknowledgments changes placement/cancel latency from 2/3 to 4/6 synthetic units. The same seeds are reused across profiles for sensitivity comparison. The experiment comprises 216 pairs, 432 replays.

From the repository root:

```sh
PYTHONPATH=src python3 scripts/research_quote_sizing.py
```

## Results

Changes below are taper minus fixed. Negative drawdown and inventory changes indicate less exposure.

| Profile | Scenario | Fixed mean P&L | Taper mean P&L | Mean drawdown change | Mean peak inventory change | P&L wins / 12 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| default | normal | 471.90 | 457.04 | -18.96 | -2.25 | 4 |
| default | informed | 75.85 | 48.48 | -35.07 | -1.25 | 3 |
| default | sweep | 141.25 | 143.33 | -7.98 | +0.00 | 7 |
| default | wide | 646.76 | 618.05 | -19.16 | -2.17 | 3 |
| default | stale | 303.80 | 282.74 | -21.71 | -3.75 | 4 |
| default | race | 835.74 | 809.44 | -25.65 | -2.83 | 2 |
| higher_fees | normal | 417.71 | 405.12 | -19.31 | -2.25 | 4 |
| higher_fees | informed | 23.73 | -1.56 | -31.40 | -1.25 | 3 |
| higher_fees | sweep | 120.41 | 122.50 | -8.54 | +0.00 | 7 |
| higher_fees | wide | 578.13 | 552.14 | -21.14 | -2.17 | 4 |
| higher_fees | stale | 271.89 | 252.22 | -22.03 | -3.75 | 4 |
| higher_fees | race | 741.22 | 718.49 | -26.02 | -2.83 | 3 |
| slower_acks | normal | 638.90 | 604.05 | -21.69 | -2.00 | 2 |
| slower_acks | informed | 284.16 | 250.94 | -60.86 | -2.00 | 4 |
| slower_acks | sweep | 196.94 | 201.63 | -5.45 | +0.00 | 7 |
| slower_acks | wide | 891.86 | 849.01 | -23.53 | -1.33 | 2 |
| slower_acks | stale | 363.14 | 345.70 | -22.31 | -3.00 | 4 |
| slower_acks | race | 585.75 | 565.31 | -25.34 | -2.00 | 3 |

P&L and drawdown use ticks. Peak inventory uses lots. Zero risk breaches were recorded across all runs. The 58 existing tests passed.

The taper lowered mean drawdown in all 18 scenario/profile combinations. It improved mean net P&L only in sweep, where it won 7 of 12 pairs in each profile. Because these sweep comparisons reuse the same seeds and simulator, this is exploratory evidence of a risk trade-off, with no established profitability improvement. The baseline remains the P&L reference. Venue-level conclusions require an official feed, fill semantics, fees, and scoring.
