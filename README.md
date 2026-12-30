# Network Evolution Engine (NEE 2.0)

**An Evolutionary Optimization Framework for Resilient and Cost-Efficient Network Topology Design**

Network Evolution Engine (NEE 2.0) is an offline-first, full-stack Computer Networks engineering and autonomous AI decision-support platform built natively for Windows 11 (with optional Docker Compose deployment). Unlike routing protocols such as RIP or OSPF—which compute forwarding paths over a fixed graph—NEE **evolves the network topology itself** by integrating graph-theoretic analysis, capacity-enforced flow simulation, failure injection, evolutionary optimization, an autonomous 17-state AI agent, offline case-based historical learning, and a safe natural-language goal interface.

---

## Key Features

1. **Interactive Topology Designer (`React Flow` + `NetworkX`)**: Create, edit, validate, drag-position, import, and export directed/undirected topologies (`Router`, `Switch`, `Server`, `Gateway`, `Host`) with link bandwidth, latency, cost, and reliability attributes.
2. **Graph-Theoretic Analysis Engine**: Degree, degree centrality, latency-weighted betweenness and closeness centrality, articulation points (SPOFs), bridge links, connected components, algebraic connectivity (Fiedler value $\lambda_2$ via NumPy Laplacian), minimum edge cut, weighted latency diameter, and edge/node-disjoint alternative paths.
3. **Deterministic Traffic Simulation Engine**: Priority-ordered, capacity-enforced flow allocation (`shortest_latency`, `ecmp`, `capacity_aware`) separating base propagation latency from bounded M/M/1-inspired congestion delay estimates.
4. **Failure Injection Laboratory**: Systematic single-link failure sweeps plus 8 fault types (`single_node`, `single_link`, `multi_node`, `multi_link`, `bandwidth_reduction`, `traffic_surge`, `latency_increase`, `combined`).
5. **Evolutionary Optimization Engine**: Genetic Algorithm (corrected mutation-operator weights, tournament selection, elitism, connectivity-repaired crossover, 6 topology mutations), domain-aware Greedy hill-climbing, and Random Search baseline under exact `FitnessEngine.evaluate` call accounting and hard feasibility constraints.
6. **Bounded Non-Blocking Execution**: Single-process `BoundedJobExecutor` (`max_workers=2`, `max_queue_size=8`) supporting queued/running cancellation, graceful shutdown, startup recovery (marking interrupted jobs `failed`), and async comparison jobs (`/api/optimization/compare/jobs`).
7. **Autonomous AI Optimization Copilot (17-State Agent)**: Single-command offline orchestration (`Analyze → Diagnose → Plan → Retrieve Historical Evidence → Select Strategy → Optimize → Adapt → Independently Validate → Report`) with immutable topology snapshots, frozen original infrastructure budgets, decision traces, and downloadable JSON/Markdown reports.
8. **Offline Deterministic Case-Based Historical Learning (`paired_cases_v1`)**: Matches prior validated runs in SQLite to adapt opening strategy and retry budget splits within the exact same authorized budget (with opt-out, manual locks, and explicit replay IDs).
9. **Natural-Language Goal Interface (Offline-First + Optional LLM Adapter)**: Deterministic English parser (`/api/agent/nl/{status,parse,execute}`) with preview-and-confirm execution, clear separation between infrastructure cost ceiling and evaluation budget, unsupported constraint detection, code-enforced prompt-injection blocking, and optional admin-configured `local` / `openai_compatible` LLM endpoints (`NEE_LLM_PROVIDER=none` by default).
10. **Security, Auth & Deployment**: Local loopback mode by default (`NEE_DEPLOYMENT_MODE=local`). Optional authenticated single-instance mode (`NEE_DEPLOYMENT_MODE=authenticated`) fails closed without admin bootstrap and enforces **Argon2id** password hashing, SHA-256 DB-backed opaque expiring/revocable sessions (`HttpOnly`, `SameSite=Lax`), RBAC (`admin` / `operator` / `viewer`), rate limiting, body-size limits, security headers, additive backup-first SQLite migrations, Docker Compose (`compose.yaml`), and GitHub Actions CI.

### Topology Optimization vs. Routing Optimization

| Dimension | Routing Optimization (RIP / OSPF / ECMP) | Topology Optimization (NEE 2.0) |
| :--- | :--- | :--- |
| **Decision Space** | Forwarding tables / weights on a fixed graph | Link existence, bypass redundancy, and link capacities |
| **Structural SPOFs** | Cannot eliminate articulation points or bridge links | Adds bypass links to eliminate bridges and SPOFs |
| **Capacity Bottlenecks** | Shifts flows only where spare capacity already exists | Upgrades bottleneck links or adds parallel capacity |
| **Cost Trade-offs** | Operational/routing overhead only | Capital infrastructure cost vs. resilience and latency |

---

## Architecture

```text
Frontend (React 18 + TypeScript + Vite · 10 Lazy-Loaded Views · React Flow v12 · Recharts)
        │ REST JSON (/api/*)
FastAPI 2.0 API + Security Middleware (Argon2id Auth/RBAC · Rate Limit · Headers · Request-ID)
        ├── BoundedJobExecutor (max_workers=2, max_queue_size=8, Cancel, Recovery)
        ├── Autonomous Agent (17-State Orchestrator · NL Parser · History Policy · Validator)
        └── Deterministic Engines (TopologyManager · NetworkAnalyzer · SimulationEngine · FailureEngine
                                   FitnessEngine · EvolutionEngine · RecommendationEngine)
        │
SQLite (SQLAlchemy 2.0 ORM · WAL · FK ON · 16 Tables + schema_versions)
```

---

## Quick Start (Windows 11)

### Prerequisites
- Python **3.12** (strictly verified by `start.bat`; will not silently fall back to 3.13/3.14)
- Node.js **22+ LTS** and npm (required by `jsdom@31` in frontend tests)

### Automated Launcher
```bat
start.bat
```
Creates `.env` from `.env.example` if absent, locates/creates the Python 3.12 `backend\.venv`, installs dependencies, probes free ports `8000–8019` for FastAPI, and starts Vite on `http://localhost:5173`.

### Manual Installation
```powershell
# 1. Backend
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 2. Frontend (separate terminal)
cd frontend
npm ci
npm run dev
```

### Optional Docker Compose Deployment
```powershell
docker compose up --build
```
Serves the frontend via Nginx on `http://127.0.0.1:8080` with same-origin `/api/` proxying to the single-worker FastAPI container and a persistent SQLite volume.

---

## Environment Variables

Copy `.env.example` to `.env` (no external API keys are required for offline mode):
- **Core**: `NEE_HOST`, `NEE_PORT`, `NEE_DATABASE_URL`, `NEE_CORS_ORIGINS`, `NEE_LOG_LEVEL`
- **Safety & Executor**: `NEE_MAX_NODES`, `NEE_MAX_LINKS`, `NEE_MAX_DEMANDS`, `NEE_MAX_OPTIMIZATION_EVALUATIONS`, `NEE_MAX_CONCURRENT_JOBS`, `NEE_MAX_QUEUED_JOBS`
- **Optional LLM (default offline)**: `NEE_LLM_PROVIDER=none` (`none` | `local` | `openai_compatible`), `NEE_LLM_BASE_URL`, `NEE_LLM_MODEL`, `NEE_LLM_API_KEY`, `NEE_LLM_ALLOW_EXTERNAL_DATA=false`
- **Optional Auth (default local)**: `NEE_DEPLOYMENT_MODE=local` (`local` | `authenticated`), `NEE_AUTH_REQUIRED=false`, `NEE_BOOTSTRAP_ADMIN_USERNAME`, `NEE_BOOTSTRAP_ADMIN_PASSWORD`, `NEE_RATE_LIMIT_REQUESTS_PER_MINUTE=600`

---

## Screenshots

### Overview Dashboard
![Overview Dashboard](docs/nee_v2_final_release/screenshots/overview.png)

### AI Optimization Copilot (Natural-Language Preview & Confirm)
![AI Optimization Copilot](docs/nee_v2_final_release/screenshots/copilot_nl_preview.png)

### Network Analysis
![Network Analysis](docs/nee_v2_final_release/screenshots/analysis.png)

---

## Verification & Benchmarks

### Automated Suites
```powershell
# Backend tests (65 passed)
backend\.venv\Scripts\python.exe -B -m pytest -q backend/app/tests

# Frontend TypeScript, Vitest (5 passed), and production build
cd frontend
npx tsc --noEmit
npm test -- --no-cache
npm run build

# Real Chrome Playwright E2E (10/10 views)
cd ..
uv pip install --python backend/.venv/Scripts/python.exe -r backend/requirements-browser.txt
backend\.venv\Scripts\python.exe -B scripts/browser_validation.py

# Dependency security audits (0 known vulnerabilities)
backend\.venv\Scripts\python.exe -m pip_audit -r backend\requirements.txt
cd frontend
npm audit --omit=dev
npm audit
```

### Final 750-Run Held-Out Scientific Benchmark (`experiments/nee_v2_final/`)
Evaluated **30 held-out topologies** (10 Campus, 10 Enterprise, 10 Data-Center) × **5 seeds** (`301..305`) × **5 configurations** = **750 runs** at an identical **100-fitness-call** budget (with a separate frozen 24-run historical evidence corpus):

| Configuration | Cluster Mean Fitness | Median | Bootstrap 95% CI | Feasibility |
| :--- | :---: | :---: | :---: | :---: |
| **`greedy`** | **`0.7833`** | **`0.7834`** | `[0.7662, 0.7998]` | **`100.0%`** |
| `genetic_algorithm` | `0.7657` | `0.7805` | `[0.7386, 0.7882]` | `98.0%` |
| `agent_with_history` | `0.6964` | `0.7662` | `[0.6232, 0.7590]` | `87.3%` |
| `agent_no_history` | `0.6956` | `0.7662` | `[0.6228, 0.7578]` | `87.3%` |
| `random_search` | `0.5407` | `0.6416` | `[0.4606, 0.6140]` | `76.0%` |

*(Historical ablation across 150 paired runs: eligible cases retrieved on `120/150` unseen runs, opening strategy changed on `10/150` runs, mean delta `+0.0008`.)*

---

## Documentation & Presentation

- [Final Release Verification Report](docs/nee_v2_release_closure/NEE_FINAL_RELEASE_VERIFICATION.md)
- [Final Release ChatGPT Handover](docs/nee_v2_final_release/NEE_FINAL_CHATGPT_HANDOVER.md)
- [Final Master Implementation Report](docs/nee_v2_final_release/NEE_FINAL_MASTER_IMPLEMENTATION_REPORT.md)
- [Phase 7 Scientific Benchmark Report](docs/nee_v2_final_release/NEE_PHASE7_SCIENTIFIC_BENCHMARK_REPORT.md)
- [Faculty Demonstration Guide](docs/nee_v2_final_release/FACULTY_DEMONSTRATION.md)
- [Viva Questions & Answers](docs/nee_v2_final_release/VIVA_QUESTIONS_AND_ANSWERS.md)
- [Final 9-Slide Presentation](presentation/NEE_Final_Project_Presentation.pptx) · [Content Markdown](presentation/NEE_Final_Presentation_Content.md)
- [Windows 11 & Optional WSL2 Mininet Setup](docs/WINDOWS_SETUP.md)

---

## Known Limitations

- **Graph Flow Simulation vs. Packet Emulation**: Steady-state capacity-enforced flow model with M/M/1-inspired queuing delay estimates; does not simulate packet-level TCP dynamics or BGP/OSPF convergence timers.
- **Synthetic Benchmarks**: Topology costs, reliabilities, and traffic demands are synthetic datasets.
- **Single-Process Executor**: `BoundedJobExecutor` holds queue state in-memory (single Uvicorn worker required).
- **Tight-Budget Multi-Attempt Trade-off**: Splitting a `100`-call budget across 3 agent attempts (`split_v1`, active default) reduces feasibility on hard Data-Center topologies compared to single-shot `greedy`. Experimental candidate `budget_aware_v2` is retained for evaluation.
- **Optional Presentation Tooling**: `pillow 13.0.0` (only installed for optional `python-pptx` slide generation, not in `backend/requirements.txt`) has an unpatched upstream advisory (`CVE-2026-137940`).
