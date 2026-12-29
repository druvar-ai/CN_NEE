# NEE 2.0 Phase 3 — Changelog

- Added `backend/app/models/agent.py` (`agent_runs`, `agent_steps`, `agent_attempts`, `agent_results`).
- Added `backend/app/schemas/agent.py` (17 explicit states, 7 goal presets, typed request/response schemas).
- Added modular `backend/app/services/agent/` package (11 files including `__init__.py`).
- Added `backend/app/api/agent_routes.py` (9 REST endpoints under `/api/agent/*`).
- Updated `backend/app/database.py` (`init_db` imports `app.models.agent`).
- Updated `backend/app/services/job_executor.py` (`recover_interrupted_jobs` recovers interrupted `agent_runs`).
- Updated `backend/app/main.py` (mounts `agent_routes.router`).
- Added `frontend/src/pages/CopilotPage.tsx` and integrated into `types/network.ts`, `services/api.ts`, `Sidebar.tsx`, and `App.tsx`.
- Added `backend/app/tests/test_agent_phase3.py` (7 comprehensive tests) and `frontend/src/test/CopilotPage.test.tsx`.
- Added `experiments/nee_v2_phase3_agent/phase3_agent_smoke_eval.csv` and `phase3_agent_smoke_manifest.json`.
- Fixed two real issues caught by `ResultValidator`: frozen `max_budget` on warm-starts and reference-scale re-scoring across attempts.
