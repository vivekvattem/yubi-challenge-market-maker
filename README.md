# Yubi Problem 3 — Adversarial Market-Making Agent

A deterministic **synthetic research simulator**, with fixed-spread, inventory-skew, toxicity-aware and experimental GJR-GARCH policies. No live trading or official tournament compatibility. Profitability is measured, not assumed.

From the repository root, with Python 3.11+ and Make:

```sh
make run
```

This requires no downloads or third-party runtime dependencies. It runs the regression suite and the versioned 100-step sample; JSON metrics are printed and saved to `artifacts/sample_result.json`. Python 3.14.6 was used for recorded evidence. Without Make: `PYTHONPATH=src python3 -m unittest discover -s tests -q` then `PYTHONPATH=src python3 -m yubi_mm.cli run --input data/sample/sample.jsonl`.

```sh
make test
make evaluate  # 8 held-out seeds × 6 scenarios × 4 policies
make bench     # separate 1× / 10× timing and cProfile; slower, optional
PYTHONPATH=src python3 -m yubi_mm.cli run --scenario informed --policy inventory --seed 100
PYTHONPATH=src python3 -m yubi_mm.cli evaluate --config configs/stress.json --output artifacts/custom-stress
```

`configs/default.json` freezes policy and exchange parameters. JSONL inputs use integer `ts`, unique `seq`, `kind` (book/trade/timer), `bid/ask` for books, `price/qty/side` for trades, and optional `source_ts`. `side=+1` on a trade means aggressor buy. Unknown fields, invalid books, negative/noninteger units and conflicting duplicate IDs fail deterministically. Exact duplicates are ignored. Whole batches validate before execution; incremental calls must start at or after the processed exchange clock. This is batch replay, not a streaming socket service.

Market events update observed features → strategy proposes quotes → risk reserves pending/live/canceling exposure → exchange acknowledgments/trades update a single ledger → offline evaluation computes future markouts. Live adapters **must supply timers**, even during quiet feeds, for stale-quote suppression. Configuring timestamps in milliseconds is an adapter decision; the sample uses synthetic time units.

Recorded `artifacts/heldout/evaluation.json` contains per-seed, per-scenario, per-side markouts and paired uncertainty; its sibling `summary.csv` is the summary. `artifacts/benchmark/benchmark.json` and `profile_10x.txt` document measured workload, machine, timing scope and bottleneck. Source/config hashes bind evidence to its implementation. Timing is machine-dependent. See [evaluation](docs/EVALUATION.md), [architecture](docs/ARCHITECTURE.md), [AI audit](docs/AI_AUDIT.md) and [submission checklist](docs/SUBMISSION_CHECKLIST.md).

Container (Docker daemon required):

```sh
docker build -t yubi-mm .
docker run --rm yubi-mm
```

The Docker base is pinned to a registry-verified Python image digest. Local container execution was not verified because the daemon was unavailable. The repository’s GitHub Actions container job reports remote build/run validation separately. No dependencies need network access during the container build beyond the base image pull.

The official PDF, venue schemas, sample messages, fees, limits, deadline confirmation and coordinator details were not supplied. `adapter.py` supports only the documented local JSONL format. Official integration requires sample-message contract tests before any compatibility claim. Candidate identity is populated in `SUBMISSION.md`; the public repository is https://github.com/vivekvattem/yubi-challenge-market-maker. Coordinator details remain pending; no coordinator submission is performed.

Verify an exact committed checkout and prepare a local handoff bundle:

```sh
make verify
```

Requires Git, Make and Python. Commit intended changes first: verification rejects a dirty checkout. It checks source/config fingerprints against all five recorded evidence files and the report section order/word limit, clones the exact local SHA, times `make run`, and checks that the clone stays clean. Outputs are ignored under `artifacts/local-verification/`: `verification.json`, `make-run.log`, a SHA-named source archive, and `coordinator-draft.txt` with the exact local commit. The evidence/commit distinction avoids the report's self-referential SHA problem. This command does not verify Docker, remote access or the official deadline; the draft retains missing coordinator/repository placeholders and is never sent automatically.

The experimental `--policy gjr_garch` adapts the recurrence from prior VCFA/Veyra work without fitting inside the runtime. See [GARCH assumptions and comparison](docs/GARCH.md). GitHub Actions checks clean-clone reproduction on Python 3.11/3.14 and builds/runs the pinned Docker image. Workflow results must be verified after push; adding the workflow alone does not establish a pass.
