# Problem 3 — Adversarial Market-Making Agent

Candidate Name: Vivek Vattem
Institution & Roll Identifier: VIT Vellore | 23BCE0941
GitHub Repository Link: https://github.com/vivekvattem/yubi-challenge-market-maker
Target Commit Hash: 88fcff7421da062d6a0815430f260250f2f5fb69

The target hash identifies the verified implementation. The coordinator message identifies the exact review snapshot containing this report.

## 1. Problem Definition

Quote both sides of a synthetic market while controlling inventory, stale exposure and toxic fills. Test whether causal toxicity protection compensates for lost spread and fill opportunities. Synthetic profitability does not establish live or tournament profitability.

## 2. Solution Approach with usecase

Run `make run` to execute the tests and sample. Run `make evaluate` to compare strategies on paired scenarios. Replay identical feeds through fixed-spread, inventory-skew, toxicity and experimental GJR-GARCH policies. The use case is reproducible adversarial strategy comparison. Reservation price equals midpoint minus inventory times the configured skew; rolling absolute mid changes and directional trade-volume imbalance widen exposed quotes and reduce size. Features use only observations already processed. Hand-selected defaults are frozen; development seeds 1–2, held-out seeds 100–107 and independent stress seeds 200–203 remain separate. GJR adapts earlier VCFA/Veyra variance recursion with fixed tick-scale coefficients, causal warmup and gap resets; no per-event fitting or runtime LLM is involved.

## 3. User Interface Design wherever applicable

`make run` executes tests and the versioned sample without dependency installation. CLI options select policy, scenario, seed, config and local JSONL input. JSON/CSV outputs expose P&L, risk, fills, side-specific markouts and timing. `make evaluate` and `make bench` reproduce optional heavier experiments.

## 4. System Architecture & Technical Approach

The dependency-free Python implementation uses a local adapter and a deterministic min-heap ordered by timestamp, external-before-ack priority and stable sequence. A synchronous writer owns book, orders and ledger. Prices/lots are integers; cash uses 1/10000 tick subunits with upward per-fill fee rounding. Pending/live/canceling orders reserve risk. Conservative strict trade-through fills consume assumed queue-ahead volume and share remaining aggressor quantity. No fills are inferred merely from touches. Acknowledgment rejects stale or newly marketable passive quotes. Official adapter compatibility awaits real sample-message contract tests.

## 5. Invariants, Concurrency & Edge Conditions

Fifty-eight tests pass through unittest and pytest. Coverage includes duplicate fills, overfills, cash/position conservation, partial cancellation fills, cancel-before-ack, same-time races, worst-case pending exposure, no crossed pending replacements, stale/gap recovery, bursts, malformed inputs, deterministic replay and future-perturbation causality. Cancellation retains exposure through acknowledgment. Invalid input batches fail transactionally. Timers are required during silent feeds. Final inventory is marked without forced liquidation.

## 6. Empirical Benchmarks & Performance Metrics

There are 192 evaluation and 96 stress replays, with zero detected invariant breaches. Toxicity-minus-inventory mean P&L in ticks: normal −21.476, informed +39.859, sweep −12.492, wide +66.946, stale −20.422, race −1.700. Five of six exploratory paired 95% intervals cross zero; stale is [−39.061, −1.783]. Fixed spread has higher mean P&L in all scenarios. Toxicity sacrifices mean filled lots versus inventory in every scenario. GJR-minus-toxicity is −0.528 ticks in informed flow (95% interval [−16.923, 15.868]); other scenarios have identical economics. Reused evaluation seeds make this exploratory; no GARCH advantage is established. Per-side quantity-weighted 5/20-unit signed markouts, censored tails, drawdown, fees and peak inventory are in artifacts.

On macOS arm64/Python 3.14.6, informed/toxicity seed701 replay measures 900 external events in 0.123s, and 9,000 in 14.521s. All-event p50/p95/p99: 63/163/210µs and 602/2388/4954µs respectively. Timing includes invariant checks; exact workload/scope and source/config hashes are recorded.

## 7. Trade-Off Analysis & Scalability Limits

The measured 10× bottleneck is `assert_invariants`: historical order/fill scans, 5.212s own profile time. Proposed remediation is active-order indexing plus incremental reconciliation, retaining full audits in tests/periodic checks. The 10× workload takes roughly 118× wall time. Queue assumptions, simple flow/jumps, absent impact and coarse feature proxies limit conclusions. The image is digest-pinned. GitHub Actions passed Python 3.11, Python 3.14, and Docker build and run. Public repository access is confirmed; official tournament interface and coordinator details remain pending.

## 8. AI Assistance Audit Log

Codex (GPT-6 system identity) implemented and integrated; requested inherited-model agents supplied tests, benchmarks and read-only review. Tools included terminal/Python/Make/pytest/Git/Docker and patching. A real AI defect committed deduplication IDs before full batch validation, silently dropping valid retries. It was reproduced, corrected with transactional staging, and regression-tested. `docs/AI_AUDIT.md` records evidence and additional acknowledgment/clock fixes. Repository push is authorized; no access grant or coordinator submission occurred.
