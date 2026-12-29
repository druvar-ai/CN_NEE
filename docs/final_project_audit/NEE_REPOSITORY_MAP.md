# NEE Repository Map

- **Project**: Network Evolution Engine (NEE)
- **Repository Root**: `D:\coding\clg\CN_NEE`
- **Branch**: `main`
- **Commit**: `8716289749ec890dac0eded4067ed70e2b651af7` (`ppt updated`)
- **Working Tree (Pre-Audit)**: Clean (`nothing to commit, working tree clean`)
- **Git History**: 2 commits (`3b4ffbf v1`, `8716289 ppt updated`)

## Meaningful Directory Structure

```text
CN_NEE/
├── .env.example                 # Root environment template (no live .env committed)
├── .gitignore                   # Ignores venv, node_modules, .env, *.db, dist
├── README.md                    # Main project overview and setup guide (167 lines)
├── start.bat                    # Windows 11 automated launcher (ports 8000–8019, Vite 5173)
├── backend/
│   ├── .env.example             # Backend environment template
│   ├── requirements.txt         # 11 pinned Python packages (FastAPI, NetworkX, NumPy, etc.)
│   └── app/
│       ├── main.py              # FastAPI app entrypoint, lifespan seeding, CORS, /api/health
│       ├── config.py            # Pydantic BaseSettings (NEE_* env vars, safety limits)
│       ├── database.py          # SQLAlchemy 2.0 engine, SQLite WAL + FK PRAGMAs, get_db()
│       ├── api/
│       │   ├── topology_routes.py      # CRUD for topologies, nodes, links, demands, import/export
│       │   ├── analysis_routes.py      # POST /api/analysis/{topology_id}
│       │   ├── simulation_routes.py    # POST /api/simulation/{id} & /failures
│       │   ├── optimization_routes.py  # Background GA/Greedy/Random jobs, cancel, /compare
│       │   └── experiment_routes.py    # Persistent experiment CRUD
│       ├── models/
│       │   ├── topology.py      # TopologyModel ORM
│       │   ├── node.py          # NodeModel ORM
│       │   ├── link.py          # LinkModel ORM
│       │   └── experiment.py    # TrafficDemand, FailureScenario, OptimizationJob/Result, Experiment/Metric
│       ├── schemas/
│       │   ├── topology.py      # Pydantic v2 topology/node/link/demand schemas & validators
│       │   ├── analysis.py      # NetworkAnalysisReport schemas
│       │   ├── simulation.py    # SimulationRequest/Result & FailureLabReport schemas
│       │   └── optimization.py  # Weights, constraints, OptimizationJob, Benchmark, Experiment schemas
│       ├── services/
│       │   ├── topology_manager.py      # InMemoryTopology dataclasses + SQLAlchemy CRUD + validation (783 lines)
│       │   ├── network_analyzer.py      # Centrality, APs, bridges, Fiedler λ2, min cut, alt paths (338 lines)
│       │   ├── traffic_engine.py        # Priority sorting + bounded M/M/1 queuing delay helper (33 lines)
│       │   ├── simulation_engine.py     # Deterministic shortest_latency/ecmp/capacity_aware flow sim (385 lines)
│       │   ├── failure_engine.py        # 8 failure scenario types + systematic single-link sweeps (219 lines)
│       │   ├── fitness_engine.py        # Hard constraints + 5 soft objectives + nsga2_pareto_ranks (286 lines)
│       │   ├── evolution_engine.py      # TopologyMutator + GA, Greedy, Random Search + compare (862 lines)
│       │   ├── recommendation_engine.py # Evidence-backed rule-based modification explainer (224 lines)
│       │   └── sample_data.py           # Loads 3 synthetic JSON topologies from data/ (52 lines)
│       ├── utils/
│       │   └── logging_config.py        # Stdout formatted logging setup (21 lines)
│       └── tests/
│           ├── conftest.py
│           ├── test_api_integration.py
│           ├── test_benchmark_integrity.py
│           ├── test_evolution_and_fitness.py
│           ├── test_simulation_and_failures.py
│           └── test_topology_and_analysis.py
├── data/
│   ├── campus_network.json      # Synthetic sample topology #1
│   ├── enterprise_office.json   # Synthetic sample topology #2
│   └── datacenter_fabric.json   # Synthetic sample topology #3
├── frontend/
│   ├── index.html, package.json, package-lock.json, postcss.config.js, tailwind.config.js, tsconfig.json, vite.config.ts
│   └── src/
│       ├── main.tsx, index.css, vite-env.d.ts
│       ├── App.tsx              # Lazy-loaded 9-page shell & state coordinator (231 lines)
│       ├── types/network.ts     # TypeScript API/domain types (412 lines)
│       ├── services/api.ts      # Fetch wrapper for all /api/* endpoints (181 lines)
│       ├── components/          # MetricCard.tsx, Sidebar.tsx, TopologyGraph.tsx (462 lines)
│       ├── pages/               # 9 lazy-loaded views (3,019 lines total):
│       │   ├── OverviewPage.tsx         (240 lines)
│       │   ├── DesignerPage.tsx         (728 lines)
│       │   ├── AnalysisPage.tsx         (214 lines)
│       │   ├── SimulationPage.tsx       (370 lines)
│       │   ├── FailureLabPage.tsx       (365 lines)
│       │   ├── EvolutionPage.tsx        (477 lines)
│       │   ├── ComparisonPage.tsx       (393 lines)
│       │   ├── HistoryPage.tsx          (147 lines)
│       │   └── SettingsPage.tsx         (85 lines)
│       └── test/                # App.test.tsx, setup.ts (521 lines)
├── experiments/                 # 16 benchmark CSV/JSON artifacts (30 topologies, 450 runs, 2,700 checkpoints)
├── scripts/                     # 13 Python scripts for benchmarking, stats, plotting, replay, Playwright validation
├── docs/                        # 7 markdown docs, 2 SVG figures, 5 PNG screenshots
└── presentation/                # 2 PPTX decks + 2 markdown content files
```

## Source-Code Line Counts by Subsystem (excluding venv, node_modules, caches, git)

| Subsystem | Files | Code Lines (`.py/.ts/.tsx/.js/.css/.html`) |
| :--- | :---: | :---: |
| `backend` (root config/reqs) | 4 | 149 |
| `backend/app/api` | 6 | 627 |
| `backend/app/models` | 5 | 209 |
| `backend/app/schemas` | 5 | 518 |
| `backend/app/services` | 10 | 2,870 |
| `backend/app/tests` | 6 | 623 |
| `backend/app/utils` | 2 | 19 |
| `frontend` (root config/html) | 8 | 351 |
| `frontend/src/components` | 3 | 462 |
| `frontend/src/pages` | 9 | 3,019 |
| `frontend/src/services` | 1 | 166 |
| `frontend/src/test` | 2 | 521 |
| `frontend/src/types` | 1 | 412 |
| `scripts` | 13 | 2,601 |

## Key Observations: Unused / Legacy / Missing Artifacts

- **Unused extension point**: `nsga2_pareto_ranks()` in `backend/app/services/fitness_engine.py` is implemented and clean, but not wired into any API route, optimization loop, or UI view.
- **Duplicate/legacy script pair**: `scripts/scientific_benchmark.py` and `scripts/adversarial_and_scalability.py` (`benchmark_*` and `scalability_results.csv`) represent earlier benchmark iterations superseded by `scripts/phase3_benchmark.py`, `scripts/phase3_scalability.py`, and `scripts/phase4_statistical_and_integrity.py`.
- **Duplicate presentation files**: Two PPTX files (`NEE_College_Project_Presentation.pptx` and `NEE_Final_Project_Presentation.pptx`) and two markdown content files exist in `presentation/`.
- **No database file checked in**: `data/nee.db` does not exist in the clean clone (created dynamically on backend startup).
- **No `.env` checked in**: Only `.env.example` and `backend/.env.example` exist.
- **No installed environments**: Neither `backend/.venv/` nor `frontend/node_modules/` are present.
