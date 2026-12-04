# Scope and ownership
Build a synthetic, deterministic market-making research agent; no real trading or submission.
Main session owns src/yubi_mm/{model,engine,strategy,scenarios,adapter,cli}.py, configuration, integration and final verification.
Delegated tests agent owns tests/. Benchmark agent owns src/yubi_mm/evaluation.py and benchmark artifacts. Reviewer is read-only.

## Invariants
One synchronous state writer. Integer ticks/lots and integer cash subunits (10000 per tick); fees rounded upward per fill. Reserve all pending/live/canceling remaining exposure. Never cross outstanding opposite-side orders. Fill identifiers are idempotent; overfills fail before mutation. Cash, inventory and remaining quantity mutate atomically. Features consume only past observations. Stable event ordering: (timestamp, priority, sequence), external events before acknowledgments at ties. No automatic liquidation.

## Commands
make run; make test; make bench. Runtime uses Python standard library only. Tests use unittest and also work with pytest.

## Audit and freeze
Record actual tools, errors and corrective regression tests in docs/AI_AUDIT.md. Never invent results. No new public repository, access changes, or coordinator messages without authorization. The user explicitly authorized pushing this implementation to main of https://github.com/vivekvattem/yubi-challenge-market-maker on December 5, 2026; this does not authorize sending a coordinator submission. Identity/coordinator placeholders remain until supplied. Exact commit SHA belongs in external handoff; never claim a report contains its own commit hash.
