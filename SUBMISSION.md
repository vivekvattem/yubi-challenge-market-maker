# Problem 3 — Adversarial Market-Making Agent


Candidate Name: Vivek Vattem

Institution & Roll Identifier: VIT Vellore | 23BCE0941

GitHub Repository Link: https://github.com/vivekvattem/yubi-challenge-market-maker

Target Commit Hash: 944286b0deacc8e4fd6160163308b6149837a9f4

The target identifies the tested implementation. This report-only update has a different containing commit, recorded in the handoff; coordinator acceptance of that code/report-SHA convention remains pending.

## 1. Problem Definition

Quote both sides while controlling inventory, stale exposure and toxic fills. Measure whether protection compensates for lost spread and fill opportunities. This is a synthetic research simulator; tournament compatibility and live profitability are unverified.

## 2. Solution Approach with usecase

1. Select a policy/configuration and replay the versioned sample or validated local JSONL.
2. Observe the book, inventory and past flow; propose passive buy/sell quotes.
3. Reserve outstanding risk, then process acknowledgments, cancellations and partial fills.
4. Review fee-inclusive P&L, drawdown, inventory, fills and signed markouts.

Compare fixed spread, inventory skew, toxicity and experimental GJR-GARCH on identical feeds. Statistical rules provide causal, deterministic decisions without runtime LLM dependencies. Bounded widening and reduced size trade fill opportunities for protection; results do not justify assuming more complexity improves profitability.

## 3. User Interface Design wherever applicable

`make run` runs tests and the versioned sample, printing/saving JSON. CLI controls policy, scenario, seed, input and config. `make evaluate`, `make bench` and `make verify` reproduce comparisons, profiling and exact-commit clean-checkout checks.

## 4. System Architecture & Technical Approach

Midpoint m=(bid+ask)/2; reservation price r=floor(m)−kq for inventory q. Fixed uses k=0; inventory-aware policies use configured k. Toxicity bounds widening using rolling absolute mid changes and signed trade-volume imbalance. GJR uses an experimental fixed-parameter asymmetric variance recurrence with causal warmup/fallback.

Python enables fast iteration; standard-library-only execution simplifies reproducibility. A stable heap orders events by timestamp, external-before-ack priority and sequence; dictionaries track orders, bounded deques hold features. One synchronous writer avoids ledger races. Integer ticks/lots and cash in 1/10000-tick units avoid monetary drift; per-fill fees round upward. No optimizer or API is called during quoting.

## 5. Invariants, Concurrency & Edge Conditions

Worst-case position includes all pending/live/canceling residual exposure: q+buy_exposure≤limit and q−sell_exposure≥−limit. Cancellation releases exposure only on acknowledgment. Unique fill IDs prevent duplicate accounting; overfills fail before mutation; cash/position reconcile with fills; outstanding opposite quotes cannot cross.

Fifty-eight tests cover partial cancel fills, acknowledgment races, source freshness, gaps, bursts, malformed/duplicate events, boundary positions, deterministic replay and future-perturbation causality. Strict trade-through and assumed queue-ahead volume conservatively model fills; touches alone do not fill. Timers are required during quiet feeds.

## 6. Empirical Benchmarks & Performance Metrics

Synthetic defaults: limit 20 lots, size 3, half-spread 2 ticks, skew 1, ack/cancel 2/3 time units, stale 12, fee 1 bps, queue-ahead 2, feature window 20, toxicity bound 5. Stress uses fee 3 bps, ack/cancel 5/10 and queue 5. No market impact or actual queue-position inference is claimed. Markout=side×(future_mid−fill_price), at 5/20 units; unavailable tails are censored.

Development seeds 1–2, evaluation 100–107 and stress 200–203 are separate. There are 192 evaluation and 96 stress replays with zero detected breaches. Fixed has higher mean P&L in all six scenarios. Informed-flow GJR-minus-toxicity is −0.528 ticks, exploratory 95% interval[−16.923,15.868]; no advantage is established. GJR comparisons reuse evaluation seeds.

macOS 26.5.2/arm64, Python 3.14.6, informed seed 701/toxicity: 900 external events take 0.123 s; 9,000 take 14.521 s. All-event p50/p95/p99 are 63/163/210 µs and 602/2388/4954 µs. Wall throughput is 7,340 and 620 external events/s. Timing includes full invariant checks, excludes feed generation and metric/I/O work. JSON artifacts provide exact scope/configuration and hashes.

Pinned-image local no-cache Docker build/run took 19.96 s, passed 58 tests and produced sample net P&L 24.4992 ticks. Existing base-image cache may be reused. Python 3.11/3.14 and Docker CI passed.

## 7. Trade-Off Analysis & Scalability Limits

Full historical reconciliation favors auditability over throughput. At 10× input, wall time rises approximately 118×. Measured hotspot: `assert_invariants`, 5.212 s own/13.323 s cumulative profile time. Proposed remediation: active-order indexes and incremental conserved totals, retaining periodic/full test audits; remeasure before changing language. History storage grows with replay size. Synthetic fills, absent impact and uncalibrated sampling limit generalization; official opponent/schema validation remains pending.

## 8. AI Assistance Audit Log (Mandatory)

Codex, system-identified as GPT-6, implemented/integrated with inherited-model test, evaluation and read-only review agents. Tools: terminal, Python, Make, pytest, Git, Docker and patch/collaboration utilities; no finer model identifier was exposed.

AI-generated replay initially committed deduplication IDs before validating the complete batch, dropping valid retries after rejection. Reproduction isolated poisoned `seen_events`; staging IDs transactionally fixed it. Regression `test_rejected_batch_does_not_poison_retry` passes. Additional clock and marketable-ack corrections are documented in `docs/AI_AUDIT.md`.
