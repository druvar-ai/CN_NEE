# NEE Completion Roadmap

Prioritized based on verified repository findings. Preserves all working backend engines, SQLite schema, benchmark artifacts, and 9 React views.

## P0 — Critical Blockers

### 1. Fix `TopologyMutator.mutate_random` weight-shuffle bug
- **Problem**: `rng.shuffle(ops)` shuffles operator names without shuffling `weights`, randomly decoupling mutation probabilities.
- **File**: `backend/app/services/evolution_engine.py#L204-L212`
- **Fix**: Remove `rng.shuffle(ops)` (or shuffle `zip(ops, weights)` pairs) and add unit test verifying operator frequency distribution.
- **Effort**: 15 min | **Risk**: Low (may shift GA benchmark numbers slightly on re-runs; keep existing Phase 3–4 CSVs untouched as historical snapshots).

### 2. Fix `start.bat` Python 3.12 detection & runtime verification
- **Problem**: `py -3.12` fails on hosts with Astral CPython 3.12.14, falling back to Python 3.14.0.
- **File**: `start.bat#L36-L42`
- **Fix**: Support detecting Python 3.12 cleanly (or `uv venv --python 3.12`), then run full `pytest`, `tsc --noEmit`, `npm test`, and `npm run build` to move core features from `IMPLEMENTED — NOT RUNTIME VERIFIED` to `VERIFIED WORKING`.
- **Effort**: 1–2 hrs | **Risk**: Low.

### 3. Implement Hybrid Intelligent Network Optimization Agent (Level 3–4 AI Requirement)
- **Problem**: Faculty expects an AI component capable of intelligently orchestrating the optimization workflow; currently only standalone GA/Greedy/Random exist.
- **New modules**:
  - `backend/app/services/agent_orchestrator.py`: Deterministic state-machine orchestrator (`ANALYZE → DIAGNOSE → PLAN → SELECT_STRATEGY → OPTIMIZE → ADAPT_OR_RETRY → VALIDATE → EXPLAIN → REPORT`).
  - `backend/app/api/agent_routes.py`: `POST /api/agent/run`, `GET /api/agent/runs/{id}`, optional SSE/poll progress.
  - `backend/app/models/agent.py` (or extend `experiment.py`): Store `agent_runs` and `agent_steps` (tool invoked, rationale, metrics snapshot, status).
  - `frontend/src/pages/AssistantPage.tsx` (or Copilot tab in `OverviewPage`): Single-command interface with live step-by-step reasoning trace and downloadable JSON/Markdown report.
  - Optional: Plug-in LLM tool-calling adapter (`NEE_LLM_PROVIDER` env flag, default `none` so 100% offline deterministic mode always works).
- **Effort**: 2–4 days | **Risk**: Medium (scope creep if LLM is made mandatory; keep core strictly deterministic + tool-based).

## P1 — Essential Improvements

### 4. Make `POST /api/optimization/compare` asynchronous + cap concurrent background jobs
- **Files**: `backend/app/api/optimization_routes.py`
- **Fix**: Add `threading.BoundedSemaphore` (e.g., max 2 concurrent runs) and optional background job wrapper for `/compare`.
- **Effort**: 2–3 hrs.

### 5. Fix `progress_cb` denominator when `max_evaluations` exceeds `req.generations`
- **File**: `backend/app/services/evolution_engine.py`
- **Effort**: 15 min.

## P2 — Significant Research & UX Enhancements

### 6. Wire `nsga2_pareto_ranks` into API & UI
- **Files**: `backend/app/services/fitness_engine.py`, `evolution_engine.py`, `ComparisonPage.tsx`
- **Benefit**: Interactive Cost vs. Resilience Pareto front chart.
- **Effort**: 1–2 days.

### 7. Historical Experiment Warm-Starting / Case-Based Hints
- **Benefit**: Reuse successful past topologies/strategies on similar graph sizes/categories.
- **Effort**: 1 day.

### 8. Optional Auth / API Key Gate (only if deploying publicly)
- **Benefit**: Protects endpoints outside localhost.
- **Effort**: 0.5–1 day.

## P3 — Optional Future Extensions
- Automated Mininet `TCLink` export & WSL2 packet-level validation script.
- Multi-period diurnal traffic demand matrices.
- Consolidate duplicate legacy scripts (`scientific_benchmark.py`) and duplicate PPTX files.
