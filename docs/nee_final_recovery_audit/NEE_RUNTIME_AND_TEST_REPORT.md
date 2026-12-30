# NEE 2.0 — Runtime & Test Verification Report

- **Date**: 2026-12-30
- **Python**: `3.12.14` (`backend/.venv/Scripts/python.exe`)
- **Node / npm**: `v26.13.1` / `11.20.0`
- **Playwright / Browser**: `playwright==1.56.0` + Windows Chrome `159.0.8154.113`

## Exact Executed Checks

| Check | Command | Exit Code | Result | Duration |
| :--- | :--- | :---: | :--- | :---: |
| Backend `pytest` | `backend\.venv\Scripts\python.exe -B -m pytest -v backend/app/tests` | `0` | **54 passed, 0 failed, 1 warning** | `42.79s` |
| Frontend `tsc` | `npx tsc --noEmit` | `0` | **0 errors** | — |
| Frontend `vitest` | `npm test -- --no-cache` | `0` | **2 files, 5 passed, 0 failed** | `7.76s` |
| Frontend `build` | `npm run build` | `0` | **Passed** (`CopilotPage` 22.34 kB / 5.90 kB gzip) | `4.47s` |
| Real Chrome E2E | `backend\.venv\Scripts\python.exe -B scripts/browser_validation.py` | `0` | **ALL 10/10 views PASSED** | `59s` |

## Playwright E2E Highlights (Verified Live)
- Overview metrics match API (`184.18 ms`, `100.0%`, `2` APs)
- Topology Designer create/drag/edit/delete + duplicate-node error banner
- Network Analysis, Traffic Simulation (all 3 strategies), Failure Lab (all 8 injection types + sweep)
- Evolution Engine (cancel + full run + save), Comparison (cancel + winner + all-infeasible)
- Experiment History across full browser reload, Settings & `768px` responsive viewport (`scrollWidth=768, clientWidth=768`)
- Phase 4 paired controls, method change, reports, opt-out, automatic retry allocation
- Copilot presets, reports, feasibility, snapshot history, queued + active cancellation, **and interrupted agent recovery after server restart** (`Recovered interrupted jobs on startup: 0 optimization, 0 comparison, 1 agent.`).

## Known Warnings
- 1 Starlette/AnyIO `DeprecationWarning` (`anyio.abc.BlockingPortal` alias) in backend pytest.
- Recharts zero-size container stderr warnings in JSDOM during Vitest (no failures).
