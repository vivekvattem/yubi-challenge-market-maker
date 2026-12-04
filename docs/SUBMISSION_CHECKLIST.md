# Submission readiness and coordinator handoff

The official PDF was not attached. Requirements below come from the two user-pasted plans, not independent verification of the brief. No real trading or coordinator submission was performed. User authorized pushing the implementation to the supplied public repository.

- [x] Local deterministic simulator, four policies, risk/ledger, regression tests and local JSONL adapter.
- [x] Versioned sample/default config, dependency-free Make commands, digest-pinned Dockerfile.
- [x] Held-out/stress evaluation, paired differences and 10× profile artifacts (see EVALUATION.md).
- [x] Real AI flaw, reproduction, correction and regression recorded.
- [ ] Obtain official PDF; verify header, eight sections, rubric and word limit against it.
- [x] Candidate identity supplied: Vivek Vattem, 23BCE0941, VIT Vellore.
- [x] Repository supplied: https://github.com/vivekvattem/yubi-challenge-market-maker (GitHub API confirms public).
- [ ] Assigned coordinator and channel are still pending.
- [ ] Confirm exact cutoff. The supplied plan says the PDF says Sunday 5:00 PM IST; Sunday December 6, 2026 is inferred from client Friday December 4. This is unverified.
- [ ] Obtain official feeds, sample messages, fees, position limits, scoring and latency rules; add contract tests before compatibility claims.
- [ ] Start Docker daemon and time clean cold image build + run. Digest verified; execution unverified.
- [x] User explicitly authorized pushing to main of the supplied public repository.
- [ ] Verify pushed main resolves to exact tested SHA and public reviewer access; inspect CI results.
- [ ] Confirm SHA convention with coordinator; freeze branch and prohibit post-cutoff pushes.
- [ ] User sends the coordinator message, saves sent time, acknowledgment, and any leaderboard/finals details.

Planned internal targets from supplied text (IST): Dec 5 morning engine; evening adversarial policies; Dec 6 morning evaluation; 2:30 PM clean run/reviewer checks; 4:00 PM freeze/handoff. These are planning targets, not confirmed official deadlines.

## Prepared message — do not send automatically

To: [ASSIGNED COORDINATOR / CHANNEL]

Full name: Vivek Vattem
Roll number: 23BCE0941
Institution: VIT Vellore
Problem: Problem 3 — Adversarial Market-Making Agent
Repository: https://github.com/vivekvattem/yubi-challenge-market-maker
Frozen commit: [FULL SHA FROM git rev-parse HEAD AFTER AUTHORIZED FINAL FREEZE]
Reviewer access: [VERIFIED PUBLIC ACCESS OR DESIGNATED REVIEWER PERMISSION]
Reproduction: `make run` (Python 3.11+); optional `make evaluate`, `make bench`.

Synthetic evaluation only. Official adapter compatibility is pending supplied rules/sample messages. This message carries the authoritative exact frozen commit SHA; a tracked report cannot embed its own containing commit hash. Please confirm this SHA convention and acknowledge receipt.

Sent time (IST): [NOT SENT]
Acknowledgment: [NOT RECEIVED]

## Local evidence versus submission freeze

A local implementation commit is not a remotely verified submission. Use `git status --short`, `git rev-parse HEAD`, and `git archive HEAD | tar -x -C /tmp/clean-yubi` followed by `make -C /tmp/clean-yubi run` for exact local verification. Keep commands and results outside the report commit if recording its own SHA. Do not substitute a parent commit or source hash for the authoritative frozen SHA. Timings below are machine-specific and do not prove a cold Docker build under three minutes.

Report length: 677 whitespace-delimited words including header and section titles (limit 800). Final test suite: 58 tests pass via unittest and pytest. Exact local commit and clean-run elapsed time are recorded in the final handoff outside the tracked report.

Run `make verify` after committing intended changes. It creates a local source archive and `coordinator-draft.txt` with Vivek Vattem, 23BCE0941 and the verified exact local SHA. These files live in ignored `artifacts/local-verification/` and must be regenerated after any new commit. They are local preparation only: remote reviewer access, official rules/deadline and sending remain pending.
