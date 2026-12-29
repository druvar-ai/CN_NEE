# NEE 2.0 Phase 2 — Implementation Report

## 1. Executive Summary

Phase 2 stabilized the core Network Evolution Engine (NEE) codebase, installed reproducible project-local Python 3.12 and Node.js dependencies, verified baseline and post-fix automated test suites, fixed the confirmed mutation-probability and progress-reporting defects, replaced unrestricted daemon threads with a reusable bounded single-process job executor, introduced a non-blocking comparison workflow with progress and cancellation, and executed a live HTTP end-to-end verification and separate stabilization smoke benchmark.

**Phase 2 Scope Boundary**: No autonomous AI agent, LLM, ML, RL, Pareto front UI, or historical learning was implemented. Those belong to Phase 3.

## 2. Confirmed Defects & Fixes

1. **`start.bat` Python 3.12 Discovery Defect (FIXED)**
   - Previous behavior: `py -3.12` failed on hosts with Astral-managed CPython 3.12.14 and silently fell back to unrestricted `python` (Python 3.14.0).
   - Fixed: Discovers Python 3.12 safely in order: existing valid `backend\.venv` → `NEE_PYTHON_EXE` (verified 3.12) → `py -3.12` → `uv python find 3.12` → `python` on `PATH` (only if verified 3.12). Never silently falls back to Python 3.13/3.14, never deletes an existing incompatible venv, supports paths with spaces, preserves port probing (`8000–8019`) and Vite proxy (`5173`).
2. **`TopologyMutator.mutate_random` Weight-Shuffle Bug (FIXED)**
   - Previous behavior: `rng.shuffle(ops)` shuffled operator names in-place without shuffling `weights`, randomly decoupling intended probabilities (`0.22, 0.25, 0.22, 0.11, 0.12, 0.08`) on every mutation call.
   - Fixed: Introduced `TopologyMutator.MUTATION_OPERATORS` constant tuple list and `TopologyMutator.select_mutation_order(rng, k=4)` preserving exact operator-to-weight mapping.
   - Impact: Historical Phase 3–4 benchmark CSVs remain **untouched**; Greedy (which does not use `mutate_random`) still matches historical output bit-for-bit, while corrected GA/Random sequences are 100% deterministic under fixed seeds.
3. **Optimization Progress Denominator & Clamping (FIXED)**
   - Previous behavior: `progress_cb` passed `req.generations` even when `max_evaluations` permitted `gen > req.generations`.
   - Fixed: Passes `effective_total = max(req.generations, gen)` when `max_evaluations` is set; backend clamps `progress` monotonically to `[0.0, 0.99]` while running and `1.0` on completion; frontend progress bars clamp strictly to `[0, 100]%`.
4. **Unrestricted Background Threads & Missing Restart Recovery (FIXED)**
   - Created reusable `backend/app/services/job_executor.py` (`BoundedJobExecutor`) with configurable `max_concurrent_jobs = 2`, `max_queued_jobs = 8`, `job_shutdown_timeout_seconds = 5.0`.
   - Supports cooperative cancellation for queued & running jobs, explicit HTTP `429` queue-full rejection, graceful shutdown cancellation, race-condition guards before final DB commit, and startup recovery marking interrupted `pending`/`running` jobs as `failed` (never `completed`).
5. **Stale SQLAlchemy Session Read on Job Polling (FOUND & FIXED DURING TESTING)**
   - Added `db.expire_all()` in `get_optimization_job` and `get_comparison_job` so polling immediately observes terminal states committed by worker threads (even under shared-session test clients).
6. **Synchronous `/api/optimization/compare` Blocking Risk (FIXED)**
   - Added `ComparisonJobModel` (`comparison_jobs` table — zero schema breakage to existing 9 tables) and non-blocking endpoints:
     - `POST /api/optimization/compare/jobs` (`202 Accepted`)
     - `GET /api/optimization/compare/jobs`
     - `GET /api/optimization/compare/jobs/{job_id}`
     - `POST /api/optimization/compare/jobs/{job_id}/cancel`
     - `GET /api/optimization/executor/status`
   - Retained `POST /api/optimization/compare` for backward compatibility guarded by `max_sync_compare_budget = 120` and `max_sync_compare_repeats = 3` (returns HTTP `400` if exceeded).
   - Updated `ComparisonPage.tsx` to use the non-blocking job workflow with live progress bar and cancel button.

## 3. Modified & Added Source Files

- `start.bat` (updated)
- `backend/app/config.py` (updated)
- `backend/app/main.py` (updated)
- `backend/app/models/experiment.py` (added `ComparisonJobModel`)
- `backend/app/schemas/optimization.py` (added `ComparisonJobRead`)
- `backend/app/services/job_executor.py` (**new**)
- `backend/app/services/evolution_engine.py` (updated)
- `backend/app/api/optimization_routes.py` (updated)
- `backend/app/tests/test_phase2_stabilization.py` (**new**)
- `backend/app/tests/test_benchmark_integrity.py` (updated to separate historical integrity from corrected-weight determinism)
- `frontend/src/types/network.ts` (updated)
- `frontend/src/services/api.ts` (updated)
- `frontend/src/pages/ComparisonPage.tsx` (updated)
- `frontend/src/pages/EvolutionPage.tsx` (updated)
- `experiments/nee_v2_phase2/phase2_smoke_benchmark.csv` (**new**)
- `experiments/nee_v2_phase2/phase2_smoke_manifest.json` (**new**)

## 4. Remaining Limitations

- Single-process in-memory job queue (no Redis/Celery; interrupted jobs on process restart are marked `failed`).
- Playwright is not installed in `backend/.venv`, so automated browser screenshot capture was **not** re-run in Phase 2 (live HTTP E2E against Uvicorn + temp SQLite DB was executed and passed).
- `npm ci` reported 8 audit vulnerabilities in transitive/dev dependencies (not auto-fixed with `--force` to preserve lockfile stability).
- No authentication/RBAC/rate limiting (localhost academic demonstration scope).
