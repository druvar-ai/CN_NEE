# NEE 2.0 Phase 2 — ChatGPT Handover Document

This self-contained document summarizes the **stabilized NEE 2.0 baseline** after Phase 2 completion (`main` @ `8716289749ec890dac0eded4067ed70e2b651af7` + uncommitted Phase 2 edits). The repository is now **verified and ready for Phase 3 (Autonomous Intelligent Orchestration Agent)**.

## 1. Current Verified Baseline

- **Backend**: `CPython 3.12.14` (`backend\.venv`), FastAPI `0.115.6`, NetworkX `3.4.2`, NumPy `2.2.1`, Pandas `2.2.3`, Pydantic `2.10.4`, SQLAlchemy `2.0.36`, SQLite (WAL + FK ON).
- **Frontend**: `Node v26.13.1`, `npm 11.20.0`, React `18.3.1`, TypeScript `5.6.3`, Vite `6.4.6`, `@xyflow/react 12.3.6`, Recharts `2.15.0`.
- **Tests**:
  - Backend `pytest`: **25 passed, 0 failed, 1 warning** (`7.12s`).
  - Frontend `tsc --noEmit`: **0 errors**.
  - Frontend `vitest`: **2 passed, 0 failed** (`2.22s`).
  - Frontend `vite build`: **PASSED** (`index` 12.21 kB / 4.26 kB gzip).
  - Live HTTP smoke (Uvicorn + temp SQLite DB): **ALL PASSED** (health, seed, analysis, simulation, failures, sync compare guard, async compare run + cancel, greedy optimization, experiment persistence).
  - Playwright browser screenshots: **NOT RUN** (`playwright` not installed in `backend/.venv`).

## 2. What Changed in Phase 2

1. **`start.bat`**: Strict Python 3.12 discovery (`backend\.venv` → `NEE_PYTHON_EXE` → `py -3.12` → `uv python find 3.12` → `python` on PATH only if 3.12). Never falls back to 3.13/3.14.
2. **Mutation-weight bug fixed** (`backend/app/services/evolution_engine.py`): `TopologyMutator.MUTATION_OPERATORS` + `select_mutation_order()` eliminates the `rng.shuffle(ops)` probability decoupling bug.
3. **Progress invariants fixed**: Bounded monotonic `[0.0, 1.0]` progress; `effective_total = max(req.generations, gen)` under `max_evaluations`.
4. **New reusable execution service** (`backend/app/services/job_executor.py`):
   - `BoundedJobExecutor(max_workers=2, max_queue_size=8)`
   - `get_job_executor().submit(job_id, job_kind, task_fn, on_queued_cancel=...)`
   - `get_job_executor().cancel(job_id, reason=...)`
   - `get_job_executor().stats()`
   - `recover_interrupted_jobs(db)` (wired in `main.py` lifespan startup; marks leftover `pending`/`running` jobs as `failed`, never `completed`).
   - `shutdown(timeout_seconds=5.0)` (wired in `main.py` lifespan shutdown).
5. **New non-blocking comparison API & DB table** (`comparison_jobs`):
   - `POST /api/optimization/compare/jobs` → `202 Accepted` (`ComparisonJobRead`)
   - `GET /api/optimization/compare/jobs`
   - `GET /api/optimization/compare/jobs/{job_id}` (with `db.expire_all()`)
   - `POST /api/optimization/compare/jobs/{job_id}/cancel`
   - `GET /api/optimization/executor/status`
   - Backward-compatible `POST /api/optimization/compare` guarded by `max_sync_compare_budget=120`, `max_sync_compare_repeats=3` (returns `400` if exceeded).
6. **Frontend updated**: `ComparisonPage.tsx` uses non-blocking comparison jobs with live progress bar + cancel button; `EvolutionPage.tsx` clamps progress `[0, 100]%`.
7. **Historical benchmarks preserved**: All 16 files under `experiments/` are byte-for-byte unchanged. New 18-run stabilization smoke benchmark written to `experiments/nee_v2_phase2/`.

## 3. Clean Integration Points for Phase 3 (`AgentOrchestrator`)

Phase 3 can plug directly into existing validated building blocks with **zero rewrites**:
- **Job execution**: Submit agent orchestration runs to `get_job_executor().submit(run_id, "agent", task_fn, on_queued_cancel=...)`.
- **Analysis tool**: `NetworkAnalyzer.analyze(mem_topo, include_heavy_metrics=True)`
- **Simulation tool**: `SimulationEngine.run(mem_topo, SimulationRequest(...))`
- **Failure tool**: `FailureEngine.run_failure_suite(mem_topo, FailureTestRequest(...))`
- **Optimization tool**: `EvolutionEngine.run_optimization(mem_topo, OptimizationRequest(...), progress_cb=..., cancel_check=..., max_evaluations=...)`
- **Comparison tool**: `EvolutionEngine.run_benchmark_comparison(mem_topo, BenchmarkComparisonRequest(...), progress_cb=..., cancel_check=...)`
- **Explanation tool**: `RecommendationEngine.generate(initial_eval, best_eval)`
- **Database**: Add new `agent_runs` and `agent_steps` tables (following the same non-breaking pattern as `comparison_jobs`).
- **Recommended Phase 3 scope**: Deterministic state-machine orchestrator (`ANALYZE → DIAGNOSE → PLAN → SELECT_STRATEGY → OPTIMIZE → ADAPT_OR_RETRY → VALIDATE → EXPLAIN → REPORT`) + single-command "AI Copilot" frontend page + optional offline-safe LLM tool-calling adapter (`NEE_LLM_PROVIDER=none` by default).

## 4. Remaining Risks to Keep in Mind
- Single-process in-memory job queue (restarts fail interrupted jobs explicitly).
- `npm audit` shows 8 warnings in transitive/dev frontend packages.
- No authentication/rate-limiting (localhost academic scope).
- Playwright browser automation is not installed in `backend/.venv`.
