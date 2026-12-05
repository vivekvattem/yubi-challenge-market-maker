# Yubi Problem 3 — Adversarial Market-Making Agent

A deterministic simulator for comparing market-making strategies under inventory pressure, adverse selection, and stale market data. The adapter supports local JSONL replay. Tournament integration requires official venue specifications.

## Quick start

**Requirements:** Python 3.11+ and Make. The runtime uses the Python standard library.

```sh
make run
```

This runs the tests and a versioned 100-step sample. Metrics are printed as JSON and saved to `artifacts/sample_result.json`.

| Verified sample metric | Result |
| --- | ---: |
| Net P&L | +24.4992 ticks |
| Fills | 25 |
| Peak inventory | 6 lots |
| Risk breaches | 0 |

Sample metrics describe a single synthetic replay. See the [evaluation report](docs/EVALUATION.md) for strategy comparisons.

## Strategies

| Policy | Quoting rule |
| --- | --- |
| Fixed spread | Quotes both sides at a fixed spread around the reference price. |
| Inventory skew | Shifts quotes to reduce inventory exposure. |
| Toxicity-aware | Uses recent volatility and directional trade imbalance to adjust quote width and size. |
| Experimental GJR-GARCH | Replaces the rolling volatility proxy with an asymmetric variance recurrence adapted from VCFA/Veyra. |

Fixed spread had the highest mean P&L in all six evaluated synthetic scenarios. The GJR-GARCH experiment showed no clear improvement over the toxicity-aware policy. See the [GARCH analysis](docs/GARCH.md).

## Execution flow

1. Replay market events and update observed features.
2. Generate quotes and reserve risk for pending, live, and canceling orders.
3. Process exchange acknowledgments and fills through a single ledger.
4. Compute P&L, inventory, and future markouts in offline evaluation.

[Architecture and invariants](docs/ARCHITECTURE.md)

## Reproduce the results

| Command | Output |
| --- | --- |
| `make test` | Regression and invariant tests |
| `make evaluate` | Eight seeds × six scenarios × four policies |
| `make bench` | 1× and 10× replay timings and profiler output |
| `make verify` | Exact-commit checkout verification and local handoff bundle |

```sh
PYTHONPATH=src python3 -m yubi_mm.cli run --scenario informed --policy inventory --seed 100
PYTHONPATH=src python3 -m yubi_mm.cli evaluate --config configs/stress.json --output artifacts/custom-stress
```

- [Strategy results table](artifacts/heldout/summary.csv)
- [Per-seed results and paired uncertainty](artifacts/heldout/evaluation.json)
- [Benchmark workload and timing](artifacts/benchmark/benchmark.json)
- [10× profile](artifacts/benchmark/profile_10x.txt)

Source and configuration fingerprints tie the recorded results to the implementation. Timing depends on the machine and workload.

## Replay your own data

Policy and exchange defaults are in [default.json](configs/default.json).

| JSONL fields | Meaning |
| --- | --- |
| `ts`, `seq`, `kind` | Integer timestamp, unique sequence ID, and event kind (`book`, `trade`, or `timer`) |
| `bid`, `ask` | Book prices |
| `price`, `qty`, `side` | Trade fields. A side of `+1` is an aggressor buy. |
| `source_ts` | Optional source timestamp |

The adapter validates each batch before processing. Exact duplicates are ignored. Conflicting duplicate IDs, unknown fields, invalid books, and invalid units are rejected. Incremental batches must start at or after the exchange clock. The sample uses synthetic time units. An adapter must supply timer events during quiet periods to enforce quote freshness.

Without Make, run the tests and sample directly:

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -q
PYTHONPATH=src python3 -m yubi_mm.cli run --input data/sample/sample.jsonl
```

## Docker and CI

Start the Docker daemon before running these commands:

```sh
docker build -t yubi-mm .
docker run --rm yubi-mm
```

The base image is digest-pinned. The container runs the test suite and sample. Python 3.11, Python 3.14, and Docker passed in the [verified submission CI run](https://github.com/vivekvattem/yubi-challenge-market-maker/actions/runs/47403117203).

## Submission verification

Run `make verify` with Git, Make, Python, and a clean working tree. It checks five evidence fingerprints and the report format, clones the exact commit, times `make run`, and checks that the clone stays clean. It writes the verification JSON, run log, source archive, and coordinator draft under `artifacts/local-verification/`.

[Submission report](SUBMISSION.md) · [AI assistance audit](docs/AI_AUDIT.md) · [Submission checklist](docs/SUBMISSION_CHECKLIST.md)

## Strategy dashboard

The optional [dashboard](dashboard/README.md) shows recorded engine replays for four policies across six synthetic scenarios. Inspect quotes, fills, inventory and net P&L using playback controls, then compare the separate eight-seed evaluation. It uses committed data and has no live exchange connection.

Preview with `python3 -m http.server 4173 --directory dashboard`, then open http://localhost:4173. See the dashboard README for Vercel settings and [verification notes](dashboard/QA.md). The dashboard is developed on `feature/strategy-dashboard`; it does not alter the frozen submission.

## Experimental engine performance

On the `research/engine-performance` branch, `make run-optimized` runs the test suite and the sample through an indexed engine with per-event current-state checks, periodic full historical audits and a completion audit. Baseline strategies and the package CLI remain unchanged. [Measured parity, speed and audit trade-offs](docs/ENGINE_PERFORMANCE.md) document this optional implementation; it is not a new profitability result.
