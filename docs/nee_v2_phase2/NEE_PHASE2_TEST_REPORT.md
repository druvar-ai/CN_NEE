# NEE 2.0 Phase 2 — Test & Verification Report

## 1. Environment

- **OS**: Windows 11 (PowerShell 5.1)
- **Git Base Revision**: `8716289749ec890dac0eded4067ed70e2b651af7` (`main`)
- **Backend Python**: `CPython 3.12.14` (`backend\.venv\Scripts\python.exe`, created via `uv venv --python 3.12`)
- **Frontend Node / npm**: `v26.13.1` / `11.20.0` (`npm ci` installed 297 packages)

## 2. Pre-Fix Baseline Results

| Suite | Command | Exit Code | Result | Duration |
| :--- | :--- | :---: | :--- | :---: |
| Backend `pytest` | `backend\.venv\Scripts\python.exe -m pytest -v app\tests` | `0` | **18 passed**, 1 warning | 4.98s |
| Frontend `tsc` | `npx tsc --noEmit` | `0` | Passed (0 errors) | — |
| Frontend `vitest` | `npm test` | `0` | **2 passed** (1 file) | 2.30s |
| Frontend `build` | `npm run build` | `0` | Passed (`index` 11.92 kB / 4.22 kB gzip) | 2.96s |

## 3. Final Post-Fix Automated Results

| Suite | Command | Exit Code | Result | Duration |
| :--- | :--- | :---: | :--- | :---: |
| Backend `pytest` | `backend\.venv\Scripts\python.exe -m pytest -v app\tests` | `0` | **25 passed**, 1 warning | 7.12s |
| Frontend `tsc` | `npx tsc --noEmit` | `0` | Passed (0 errors) | — |
| Frontend `vitest` | `npm test` | `0` | **2 passed** (1 file) | 2.22s |
| Frontend `build` | `npm run build` | `0` | Passed (`index` 12.21 kB / 4.26 kB gzip, `ComparisonPage` 12.03 kB) | 3.07s |

### Known Warnings
- Backend pytest: 1 `DeprecationWarning` from `starlette/testclient.py:40` (`anyio.abc.BlockingPortal` alias deprecated).
- Frontend Vitest: Recharts `ResponsiveContainer` width/height `0` stderr warnings in JSDOM (no test failures).
- Frontend `npm ci`: `8 vulnerabilities (3 moderate, 2 high, 3 critical)` reported by npm audit (not force-upgraded to avoid breaking Recharts/Vite lockfile).

### New Regression Tests Added (`backend/app/tests/test_phase2_stabilization.py`)
1. `test_mutation_operator_weights_match_exact_mapping` (exact mapping + determinism + 10,000-trial frequency sanity)
2. `test_mutate_random_preserves_invariants_and_handles_unavailable_ops` (tree fallback + structural invariants)
3. `test_progress_callback_bounded_and_monotonic`
4. `test_bounded_executor_concurrency_queue_rejection_and_cancel` (`max_workers=2`, `max_queue_size=1`, queue-full error, queued cancel, shutdown rejection)
5. `test_bounded_executor_releases_capacity_after_exception`
6. `test_recover_interrupted_jobs_marks_failed_never_completed`
7. `test_async_comparison_job_api_and_sync_guard` (`400` on oversized sync `/compare`, `202` async job, progress `[0, 1]`, completion, `/executor/status`)

## 4. Live HTTP End-to-End Verification (Temporary SQLite DB)

Executed against live `uvicorn app.main:app --host 127.0.0.1 --port 8017` using `NEE_DATABASE_URL` pointing to a temporary scratch SQLite DB (`phase2_live.db`). Exit code `0`:
- `GET /api/health` → `200` (`python_version: 3.12.14`, `deterministic_graph_flow_model`)
- `GET /api/topology` → `200` (`3` seeded synthetic topologies)
- `GET /api/optimization/executor/status` → `200` (`max_workers: 2`, `max_queue_size: 8`)
- `POST /api/analysis/{id}` → `200` (`14` nodes, `7` APs, `7` bridges)
- `POST /api/simulation/{id}` → `200` (`delivery: 0.76`, `max_util: 1.0`)
- `POST /api/simulation/{id}/failures` → `200` (`4` tested, `worst: 0.4533`)
- `POST /api/optimization/compare` (oversized `budget=200, repeats=2`) → `400` (cleanly rejected)
- `POST /api/optimization/compare/jobs` → `202` → polled → `completed` (`progress=1.0`, `winner=genetic_algorithm`)
- `POST /api/optimization/compare/jobs` → `cancel` → `200` → `cancelled`
- `POST /api/optimization` (`greedy`) → polled → `completed` (`progress=1.0`, `0.1194 -> 0.1744`)
- `POST /api/experiments` → `201` (`6` metrics persisted)

## 5. Browser Verification Status

- **Automated Playwright browser verification**: **NOT RUN (Blocked — `playwright` not installed in `backend/.venv`)**. Existing React UI compiles cleanly (`tsc --noEmit` + `vite build`), passes Vitest rendering all 9 views, and passed live backend HTTP checks. Real Chromium E2E screenshot verification can be run once Playwright is installed separately.
