# Strategy dashboard

A static dashboard for inspecting recorded synthetic market-making runs. Python exports the existing engine's decisions, orders, fills and metrics to versioned JSON; the browser displays those records. Playback advances through simulated time. The JavaScript does not reimplement the trading engine or execute live strategies. There are no live market connections, API keys or server-side dependencies.

The dashboard lives on `feature/strategy-dashboard`; preparing it does not change the submitted implementation on `main`.

## Local preview

From the repository root:

```sh
python3 -m http.server 4173 --directory dashboard
```

Open [http://localhost:4173](http://localhost:4173). Serve the files over HTTP so the browser can fetch JSON and load JavaScript modules.

Run browser utility tests with Node.js and backend regressions with Python:

```sh
node --test dashboard/tests/*.test.mjs
PYTHONPATH=src:. python3 -m unittest discover -s tests -q
```

## Refresh the recorded data

From the repository root, using standard-library Python:

```sh
PYTHONPATH=src:. python3 scripts/export_dashboard_data.py --output dashboard/data
```

The default export records seed `701`, 180 steps, six scenarios and four policies. To choose another recorded feed, add `--seed INTEGER --steps INTEGER` to the export command. Snapshots capture each external-event decision; internal acknowledgments and cancellations become visible at the next snapshot. Desired quotes are proposals; the working-orders panel shows outstanding pending/live orders, including pending cancels. The evidence table separately uses the existing 300-step evaluation across seeds 100–107.

Review and commit the generated JSON along with any intended dashboard changes. Export happens locally before deployment; Vercel serves the committed files. The exporter records simulation results, not forecasts of live profitability. Historical benchmark results retain their original workload and machine context.

## Deploy on Vercel

Import `vivekvattem/yubi-challenge-market-maker` in your own Vercel account and select the dashboard branch. Use these settings:

| Setting | Value |
| --- | --- |
| Deployment branch | `feature/strategy-dashboard` |
| Root Directory | `dashboard` |
| Framework Preset | Other |
| Build Command | Override enabled, leave empty |
| Install Command | Override enabled, leave empty |
| Output Directory | `.` |
| Environment variables | None |

If using the dashboard branch as this project's production deployment, set its Production Branch accordingly in the Vercel project settings. Otherwise deploy that branch as a preview. Confirm the branch and Root Directory before deploying.

The included `vercel.json` selects no framework and explicitly skips build/install commands. `null` commands would request automatic detection; empty strings skip them. Output is the dashboard directory itself. There is no package installation or build step, no catch-all rewrite, and relative asset/data URLs are served directly. Vercel determines content types from the files.

These settings follow Vercel's official [static-project build instructions](https://vercel.com/docs/builds/configure-a-build#skip-build-step) and [configuration reference](https://vercel.com/docs/project-configuration/vercel-json), with types checked against its [JSON schema](https://openapi.vercel.sh/vercel.json). After deployment, check that the dashboard, JavaScript modules and JSON requests load successfully. Deployment is performed by the user; this repository does not assert a published Vercel URL.
