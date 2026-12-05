# AI assistance audit

## Separate dashboard continuation — December 5, 2026

Codex added a static recorded-replay dashboard on `feature/strategy-dashboard` using the official Impeccable skill 4.13.1 for frontend refinement. Actual frontend defects, corrections and verification are recorded in [dashboard QA](../dashboard/QA.md). The dashboard exporter uses the existing engine; this continuation changes no strategy source, configuration, official benchmark artifacts or submission report. Vercel deployment remains with the user.

## Actual assistance

On the client date December 4, 2026, the primary Codex session (system identity: GPT-6; no more specific model identifier exposed) designed and implemented the project. Three inherited-model Codex subagents were explicitly requested by the user and delegated after interfaces were fixed: `tests` owns tests, `benchmarks` owns offline evaluation/profiling, and `review` performs read-only review. No smaller model override was used. Record the actual session date, not the host clock, when reconciling logs.

Tools actually used: `functions.exec` orchestration with `exec_command` and `apply_patch`; `collaboration.spawn_agent`, `send_message`, `followup_task`; local Python, Make, Git and Docker CLI. Python urllib queried Docker's public authenticated registry for the immutable Python base-image digest. No runtime OpenAI API or LLM dependency exists. No official venue API or email tooling was used. The official PDF was absent; no claim is made that an AI read it.

Outputs used: primary implementation and documentation; delegated invariant/CLI/metrics tests; offline scenario/paired statistics and benchmark artifacts; review findings on transactional input validation, clock monotonicity, post-only acknowledgment and feature naming. Human review remains necessary for official rules, candidate identity and final submission.

## Real incident: rejected batch poisoned replay

The original AI-generated `Engine.run` immediately inserted each validated event into `seen_events`, before the complete batch had validated. This reproduction was executed and printed `{'bug_reproduced': True, 'bid': 0, 'decisions': []}`:

```python
engine = Engine()
try:
    engine.run([Event(0, 0, 'book', bid=99, ask=101),
                Event(1, 1, 'book', bid=101, ask=99)])
except ValueError:
    pass
engine.run([Event(0, 0, 'book', bid=99, ask=101)])
```

Diagnosis: the invalid second book rejected the batch, but the first event's identifier remained committed. A valid retry was silently treated as a duplicate, even though that book never updated engine state.

Correction: validate into a temporary map, reject invalid/conflicting/backward events before state mutation, then commit the map and enqueue the full batch. The corrected reproduction printed `{'corrected_bid': 99, 'decisions': 1}`. Regression: `ReplayTests.test_rejected_batch_does_not_poison_retry` in `tests/test_core.py`.

Additional real review corrections: reject backward incremental replay; reject negative fee rates at the ledger boundary; reject pending quotes that become marketable or stale before acknowledgment. Regression tests cover each. A manual cancellation test initially omitted a book and failed after the new acknowledgment guard; its fixture was corrected to supply a valid observed book. Wide-spread generator prints initially sat inside its displayed spread; the generator was corrected to put buy/sell prints at or beyond the corresponding displayed touch, with regression coverage.

## Evidence and limitations

Run `make test` to reproduce the regression suite. `artifacts/heldout/evaluation.json` and `artifacts/benchmark/benchmark.json` record measured metrics, source SHA256 and config SHA256. Per-event timing includes full invariant checks. No generated result, deployment, public repository, submission or acknowledgment is asserted without observed evidence. Container execution is unverified: Docker CLI exists, but the daemon was not running even after an authorized unsandboxed check. Runtime tests and clean exported checkout verification use the standard-library path.

## December 5 readiness continuation

The primary session added `scripts/verify.py` and `make verify` to repeat exact-commit clean-clone verification and generate ignored local handoff artifacts. Tests were delegated to the existing tests agent. Runtime source and trading parameters were unchanged, so prior measured source fingerprints remain applicable. Docker was retried outside the sandbox and still reported an unavailable daemon; no container result was invented. The user supplied Vivek Vattem and 23BCE0941 and said the repository would be updated later; those identity fields were populated while repository/coordinator details remain placeholders. No remote operation or submission was performed.

The expanded 46-test suite passed through both unittest and pytest. Integration review caught that the existing Docker ignore rule excluded all `artifacts/`, while the new readiness tests intentionally validate the versioned evidence. The ignore rule now excludes only generated local verification/sample outputs, retaining recorded evidence in the image build context. Docker remains unexecuted because its daemon is unavailable.

## GitHub and GJR-GARCH continuation

The user supplied `vivekvattem/yubi-challenge-market-maker`, then explicitly authorized pushing to main and adding/evaluating a separate experimental GARCH policy. GitHub connector metadata confirmed a public repository and push permission; `git ls-remote` confirmed it was empty. Existing local VCFA/Veyra GJR implementations were inspected read-only. The primary agent adapted a bounded online GJR filter with fixed tick-scale coefficients, 20-return warmup and source-time grid/gap handling. It did not transfer fitted daily coefficients or optimizer dependencies. A read-only agent reviewed recurrence/causality; tests and evaluation were delegated under the original explicit workflow. New comparisons reuse prior evaluation seeds and are labelled exploratory. Remote URL and candidate header were populated. GitHub Actions workflow references were resolved to immutable official action commits with `git ls-remote`. Push and CI evidence are recorded after actual verification.

Final pre-push checks: 58 unittest tests and 58 pytest tests passed. All five evidence reports matched current runtime source. The report remains below800 words. Economic GJR differences did not establish an advantage, so the default remains unchanged. CI and exact pushed SHA are recorded externally after publication to avoid a self-referential commit hash.
