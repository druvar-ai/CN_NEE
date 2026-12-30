# NEE 2.0 — Final Architecture

- **Frontend**: React 18 + TypeScript + Vite (`10` lazy-loaded views, React Flow v12, Recharts, `NaturalLanguagePanel`, `HistoryEvidence`).
- **Backend**: FastAPI `2.0.0` (`auth`, `topology`, `analysis`, `simulation`, `optimization`, `experiments`, `agent`, `agent/nl` routers) + security/RBAC/rate-limit/header/size middleware.
- **Execution**: Single-process `BoundedJobExecutor` (`max_workers=2`, `max_queue_size=8`, cooperative cancellation, graceful shutdown, startup interrupted-run recovery).
- **AI Stack**: Deterministic offline NL parser (`nl_interface.py`) + optional safe LLM adapter + 17-state `AgentOrchestrator` + offline case-based historical learning (`history.py`, `paired_cases_v1`) + GA/Greedy/Random + independent `ResultValidator`.
- **Database**: SQLite WAL + FK ON via SQLAlchemy 2.0 (**16 ORM tables** + `schema_versions`).
- **Deployment**: Windows `start.bat` (strict Python 3.12) + `Dockerfile.backend` / `Dockerfile.frontend` / `compose.yaml` + `.github/workflows/ci.yml`.
