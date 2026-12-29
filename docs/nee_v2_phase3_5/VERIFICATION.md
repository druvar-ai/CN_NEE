# Phase 3.5 verification and handover

The verified working tree includes the original uncommitted Phase 2 and 3 implementation. Its base commit is `8716289749ec890dac0eded4067ed70e2b651af7`. Checking out that commit alone will omit the agent. [Verification hashes](verification.sha256) identify source, configuration, input data and experiment artifacts present for this check, including untracked files. The manifest is a record of local bytes, so changes to line endings also affect hashes.

## What changed

- One unit of the evaluation budget means one call to `FitnessEngine.evaluate`. Baseline, attempt starts, uncached candidates and final validation count. A cache hit consumes no call. Standalone diagnostics, graph analysis, simulation and reporting take time but do not count as fitness calls. The agent reserves one final validation call. The engine establishes latency in its first simulation and scores warm starts against the original reference throughout.
- Method comparisons use the requested cap for each trial of each method. Early termination may leave unused calls. `trial_evaluations` records actual usage. Score summaries include every trial. Winner selection compares medians and then best scores among feasible trials only. `winner_method` is `NO_FEASIBLE_METHOD_FOUND` if all fail.
- An explicit cost ceiling takes precedence. Otherwise the original cost times the multiplier sets the ceiling, including zero and fractional amounts. Hard delivery checks use the unrounded ratio. Fitness cache identity includes the link ID, price, capacity, latency and reliability.
- An oversized explicit failure suite returns HTTP 422. Agent reports identify evaluated scenarios. The UI distinguishes individual and combined failure types.
- Strategy switches and same-method restarts determine the subsequent attempt. A manually locked method stays fixed. Timeout uses the existing terminal status `FAILED` with outcome `timed_out`. The clock is cooperative at stage, candidate and scenario boundaries. It cannot preempt an individual network analysis or simulation call.
- Independent validation gates recommendations. A structural, fingerprint or score mismatch fails the run. Infeasible candidates are diagnostic only. Legacy agent report downloads are filtered without rewriting the database. The result and terminal state commit together.
- Copilot retrieves the stored input snapshot for history and uses it for before/after highlighting. Switching networks clears stale comparison state. Polling failures are visible. Test fixtures isolate startup recovery and sample creation from the application database.

## Executed checks

| Check | Observed result |
| --- | --- |
| Python 3.12.14 and pytest | 48 passed, including 16 Phase 3.5 cases. One Starlette/AnyIO deprecation warning |
| Vitest with cache disabled | 4 passed in 2 files. Recharts emits zero-size warnings in jsdom |
| TypeScript and Vite | Type check and production build passed. A temporary build directory preserved the existing local bundle |
| Playwright 1.56.0 and Windows Chrome 159.0.8154.113 | All ten views passed on the built frontend and real FastAPI server |
| Experiment preservation | All 20 paths and SHA-256 hashes matched the pre-change snapshot |
| Git whitespace check | Passed |

The backend tests instrument actual fitness calls, including the original 35-call infeasible case, and check 25- and 59-call comparison caps. They cover fixed scoring references, zero and fractional budgets, deadline interruption, delivery precision, failure suite validation, adaptive actions, cache identity and export gating.

The browser suite checks overview metrics against the API, editor changes, duplicate-node rejection, JSON round trip, analysis, three routing strategies, eight failure types, the systematic failure sweep, optimization and comparison cancellation and completion, a comparison with no feasible method, experiment reload, and settings at 768 px. It runs all seven Copilot presets and checks JSON and Markdown downloads, infeasibility, historical graph sizes after switching from campus to data center, queued and active cancellation, and server restart recovery. One worker is intentionally configured for the queue test. The test asserts that only the deliberate duplicate-node request returns an HTTP error. The runner stops the private server during an active agent run and checks recovery using the same temporary database.

## Repeat from the repository root

Use the existing Python 3.12 virtual environment and installed frontend dependencies. Install the browser package once if needed. On machines without installed Chrome, install Chromium once with `backend/.venv/Scripts/python.exe -m playwright install chromium`.

```powershell
uv pip install --python backend/.venv/Scripts/python.exe -r backend/requirements-browser.txt
backend/.venv/Scripts/python.exe -B -m pytest -q backend/app/tests
Push-Location frontend
npm test -- --no-cache
npm run build
Pop-Location
backend/.venv/Scripts/python.exe -B scripts/browser_validation.py
```

The test runner starts and stops its own loopback API and serves `frontend/dist`. Set `NEE_BROWSER_DIST` to an absolute directory for a separate production build. No running development server is required.

## Scope limits

These checks cover Chrome on Windows and the defined acceptance scenarios. They do not establish cross-browser compatibility, high-load behavior or algorithm superiority. The launcher itself was not exercised. Historical benchmark datasets and their recorded metrics were preserved. The full benchmark was not regenerated. Future scientific comparisons should use a new output directory and the corrected accounting convention. No Phase 4 learning policy was introduced.
