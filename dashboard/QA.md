# Dashboard verification

Verified locally on the client date December 5, 2026. The dashboard is a separate demonstration branch; core strategy source, configuration, official benchmark artifacts and SUBMISSION.md are unchanged from its starting commit, `6da130db40ec411e8b144e591b65a022630d7ce4`.

## Automated checks

- Python unittest: 81 tests passed, including five exporter regressions for byte reproducibility, independent engine parity across all 24 scenario/policy traces, unchanged earlier decisions when the future feed is extended, and operation without Git or checkout metadata.
- Node's native test runner: five tests passed for signed metrics, replay bounds, shared chart scales, finite domains and missing observations. No npm dependencies are needed.
- Real Chrome browser: 104 interaction checks passed at each iframe viewport of 320, 390, 768 and 1440 pixels. Checks cover all six scenarios and four policies, displayed P&L/fills/inventory parity, scrubbing, stepping, fill details, playback, pause, rapid play/pause, navigation names, runtime errors and page overflow. The exact viewport is set by the test iframe; the macOS headless outer window has a 500-pixel minimum.

Repeat the commands in [README.md](README.md), then open `/tests/browser.test.html?width=390` on the preview server. The page reports PASS/FAIL and every completed check. Replace the width with 320, 768 or 1440 to inspect other layouts. It uses actual dashboard controls and the committed data. A native headless Chrome `--dump-dom --virtual-time-budget=15000` run can capture the report without manual interaction.

## Frontend design review

The user requested Impeccable. Its official skill, version 4.13.1, was installed and used for a scoped polish pass in Operate mode: readable task labels, restrained surfaces, consistent numeric alignment, stronger contrast, visible bid/ask and fill legends, and mobile policy/replay controls. Final full-page renders were inspected at 1440×1100 and 390×844 using `impeccable shot`.

One manual `impeccable detect` pass found low-contrast loading text and observed-book numbers, a short wrapped caption, and an em-dash advisory. The text colors were corrected to `#58687b` and `#526478`, and the caption was shortened. The em dashes are intentional numeric placeholders before data arrives, not prose punctuation. No rule was disabled. The detector was not rerun to manufacture a clean scan. Impeccable reported absent project hooks; installing them is outside this dashboard refinement.

## Actual AI-assisted defects and corrections

Codex assisted with the exporter, interface and tests. Review found that collapsed navigation lost accessible link names and rapid pause/play could leave duplicate scheduled animation loops. Explicit navigation labels and a single cancelable event timer corrected these defects. Playback was also changed from animation-frame polling to a discrete timer after the headless interaction check did not advance reliably. Browser regressions now exercise playback, pause, rapid toggling and collapsed link names. No trading-engine behavior was changed.

Vercel deployment has not been performed by this work. The configuration serves committed static assets with no framework, install command, build step, runtime API or environment secrets. The user must select this branch and the `dashboard` root when importing the repository.

The first remote container check exposed another actual AI-assisted bug: the exporter unconditionally invoked Git for provenance, but the pinned slim Python image contains no Git. The exporter now records `sourceCommit: null` when Git or checkout metadata is unavailable, retaining all source/exporter/feed fingerprints and engine-parity checks. No extra container packages or test skips were added. Regression tests exercise both missing Git and missing checkout metadata.

After that fix, a local no-cache build on Docker Desktop 28.4.0 (Linux/aarch64) took 12.93 seconds, and `docker run --rm yubi-mm:dashboard-verify` took 4.67 seconds, both exit 0. The container passed all 81 tests, then the original sample produced net P&L 24.4992 ticks, 25 fills and zero risk breaches. These are sample results, distinct from the dashboard's seed-701 recorded replay.
