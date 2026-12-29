# NEE 2.0 Phase 2 — Changelog

- **Fixed `start.bat`**: Replaced unrestricted Python fallback with strict Python 3.12 discovery (`backend\.venv` → `NEE_PYTHON_EXE` → `py -3.12` → `uv python find 3.12` → `python` on PATH only if 3.12). Added quoting for spaces in paths and `npm ci`.
- **Fixed `backend/app/services/evolution_engine.py`**:
  - Replaced `rng.shuffle(ops)` bug in `TopologyMutator.mutate_random` with `MUTATION_OPERATORS` and `select_mutation_order()` preserving exact weights.
  - Fixed `progress_cb` denominator when `max_evaluations` exceeds `req.generations`.
  - Added `progress_cb` and `cancel_check` support to `EvolutionEngine.run_benchmark_comparison()`.
- **Added `backend/app/services/job_executor.py`**: Reusable `BoundedJobExecutor` (`max_workers=2`, `max_queue_size=8`, cooperative queued/running cancellation, graceful shutdown, and startup recovery marking interrupted jobs `failed`).
- **Updated `backend/app/config.py`**: Added `max_concurrent_jobs`, `max_queued_jobs`, `job_shutdown_timeout_seconds`, `max_sync_compare_budget`, `max_sync_compare_repeats`.
- **Updated `backend/app/models/experiment.py` & `backend/app/schemas/optimization.py`**: Added `ComparisonJobModel` (`comparison_jobs` table) and `ComparisonJobRead`.
- **Updated `backend/app/main.py`**: Integrated executor startup reset, `recover_interrupted_jobs(db)`, and shutdown draining in FastAPI `lifespan`.
- **Updated `backend/app/api/optimization_routes.py`**:
  - Routed optimization jobs through `BoundedJobExecutor` with HTTP `429`/`503` saturation handling and cancel/complete race guards.
  - Added `POST/GET /api/optimization/compare/jobs`, `GET /api/optimization/compare/jobs/{id}`, `POST /api/optimization/compare/jobs/{id}/cancel`, and `GET /api/optimization/executor/status`.
  - Guarded synchronous `POST /api/optimization/compare` with workload limits.
  - Added `db.expire_all()` to polling GET handlers to avoid stale SQLite snapshots.
- **Updated Frontend** (`network.ts`, `api.ts`, `ComparisonPage.tsx`, `EvolutionPage.tsx`): Wired non-blocking comparison job submission, live progress bar, and cancel button; clamped progress displays to `[0, 100]%`.
- **Added Tests** (`test_phase2_stabilization.py`) and separated historical artifact validation from corrected-weight determinism in `test_benchmark_integrity.py`.
- **Added Smoke Benchmark**: `experiments/nee_v2_phase2/phase2_smoke_benchmark.csv` and `phase2_smoke_manifest.json`.
