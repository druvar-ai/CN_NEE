# Network Evolution Engine (NEE)

**An Evolutionary Optimization Framework for Resilient and Cost-Efficient Network Topology Design**

Network Evolution Engine (NEE) is a full-stack academic Computer Networks engineering platform built natively for Windows 11. Unlike routing protocols such as RIP or OSPF—which compute forwarding paths over a fixed graph—NEE **evolves the network topology itself** by integrating graph-theoretic analysis, capacity-enforced flow simulation, failure injection, and evolutionary optimization.

---

## Overview & Key Features

1. **Interactive Topology Designer (`React Flow` + `NetworkX`)**: Create, edit, validate, drag-position, import, and export directed/undirected network topologies (`Router`, `Switch`, `Server`, `Gateway`, `Host`) with link bandwidth, latency, cost, and reliability attributes.
2. **Graph-Theoretic Analysis Engine**: Computes degree, degree centrality, latency-weighted betweenness and closeness centrality, articulation points (single points of failure), bridge links, connected components, algebraic connectivity (Fiedler value via NumPy Laplacian), minimum edge cut, weighted latency diameter, and edge/node-disjoint alternative paths.
3. **Deterministic Traffic Simulation Engine**: Priority-ordered, capacity-enforced flow allocation (`shortest_latency`, `ecmp`, `capacity_aware`) separating base propagation latency from bounded M/M/1-inspired congestion delay estimates.
4. **Failure Injection Laboratory**: Executes systematic single-link failure sweeps plus custom node/link outages, bandwidth reduction, traffic surges, latency spikes, and combined scenarios.
5. **Evolutionary Optimization Engine**: Genetic Algorithm (tournament selection, elitism, connectivity-repaired crossover, and 6 topology mutations) with hard feasibility constraints evaluated separately from 5 normalized `[0, 1]` soft objectives, plus an `nsga2_pareto_ranks` Pareto extension point.
6. **Empirical Algorithm Comparison**: Fair evaluation-checkpointed comparison across Genetic Algorithm, Greedy Optimization, and Random Search under identical topologies, constraints, failure suites, and evaluation budgets.
7. **Explainable Recommendations**: Generates evidence-backed modification reports citing actual computed centrality, SPOF, failure survival, latency, utilization, and cost deltas.
8. **Persistent Experiment History**: SQLite + SQLAlchemy 2.0 persistence across application restarts.

9. **Offline AI Optimization Copilot**: Select a goal and let the deterministic agent diagnose, plan, choose Greedy or GA, retry within the authorized budget and independently validate the result. Review the decision trace, original snapshot and JSON or Markdown report. No external model is required.

### Topology Optimization vs. Routing Optimization

| Dimension | Routing Optimization (RIP / OSPF / ECMP) | Topology Optimization (NEE) |
| :--- | :--- | :--- |
| **Decision Space** | Forwarding tables / weights on a fixed graph | Link existence, bypass redundancy, and link capacities |
| **Structural SPOFs** | Cannot eliminate articulation points or bridge links | Adds bypass links to eliminate bridges and SPOFs |
| **Capacity Bottlenecks** | Shifts flows only where spare capacity already exists | Upgrades bottleneck links or adds parallel capacity |
| **Cost Trade-offs** | Operational/routing overhead only | Capital infrastructure cost vs. resilience and latency |

---

## Architecture

```
┌──────────────────────────────────────────────────────────────────────┐
│                  Frontend (React + TypeScript + Vite)                │
│ 10 Lazy-Loaded Views · React Flow Canvas · Recharts · Tailwind CSS   │
└───────────────────────────────┬──────────────────────────────────────┘
                                │ REST JSON (/api/*)
┌───────────────────────────────▼──────────────────────────────────────┐
│                     Backend API (FastAPI + Pydantic)                 │
│  topology · analysis · simulation · optimization (async jobs) · exp  │
└───────┬───────────────────────┬───────────────────────┬──────────────┘
        │                       │                       │
┌───────▼────────┐   ┌──────────▼──────────┐   ┌────────▼─────────────┐
│ TopologyManager│   │ Analysis & Sim      │   │ Evolution & Fitness  │
│ (NetworkX)     │   │ NetworkAnalyzer     │   │ FitnessEngine        │
│                │   │ SimulationEngine    │   │ EvolutionEngine      │
│                │   │ FailureEngine       │   │ RecommendationEngine │
└───────┬────────┘   └─────────────────────┘   └──────────────────────┘
        │
┌───────▼──────────────────────────────────────────────────────────────┐
│               Persistence (SQLite + SQLAlchemy 2.0 ORM)              │
└──────────────────────────────────────────────────────────────────────┘
```

---

## Technology Stack

- **Backend**: Python 3.12, FastAPI, Uvicorn, NetworkX, NumPy, Pandas, Pydantic v2, SQLAlchemy 2.0, SQLite
- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS, React Flow (`@xyflow/react`), Recharts, Lucide React
- **Testing**: `pytest`, `httpx`, `vitest`, React Testing Library
- **Optional Emulation**: Mininet via WSL2/Ubuntu (documented in [docs/WINDOWS_SETUP.md](docs/WINDOWS_SETUP.md))

---

## Installation & Startup (Windows 11)

### Prerequisites
- Python 3.12 (the launcher checks the minor version)
- Node.js 20+ LTS and npm

### Automated Launcher
Run `start.bat` from the repository root:
```bat
start.bat
```
`start.bat` verifies Python/Node/npm, creates `.env` from `.env.example` if absent, creates `backend\.venv` and installs dependencies if needed, selects the first available port in `8000–8019` for FastAPI (avoiding Windows port `8000` conflicts automatically), and starts Vite on `http://localhost:5173`.

### Clean Manual Installation
```powershell
# 1. Backend setup
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 2. Frontend setup (in a second terminal)
cd frontend
npm ci
npm run dev
```

---

## Screenshots

### Overview Dashboard
![Overview Dashboard](docs/screenshots/overview.png)

### Evolutionary Optimization Engine
![Evolutionary Optimization Engine](docs/screenshots/evolution.png)

### Before / After Optimization Comparison
![Optimization Comparison](docs/screenshots/comparison.png)

---

## Demonstration Workflow

1. **Select or Design a Topology**: Open **Overview** to inspect one of the three seeded synthetic networks (`Small Campus Network`, `Enterprise Office Network`, `Data-Center Spine-Leaf Fabric`), or build a custom graph in **Topology Designer** and validate it.
2. **Analyze Structural Weaknesses**: Open **Network Analysis** to inspect articulation points (amber SPOF badges), bridge links (red dashed edges), latency-weighted centralities, and alternative path counts.
3. **Simulate Baseline Traffic**: Open **Traffic Simulation**, select `capacity_aware`, `ecmp`, or `shortest_latency`, and inspect per-link utilization and separated base vs. congestion delay.
4. **Stress-Test Failures**: Open **Failure Laboratory**, select saved presets or inject custom node/link outages and traffic surges, and inspect worst-case delivery degradation.
5. **Evolve & Compare**: Open **Evolution Engine**, configure weights/constraints/seed, launch background GA optimization, review explainable recommendations, persist the experiment, and inspect **Optimization Comparison** (Before/After topologies + Random vs. Greedy vs. GA benchmark) and **Experiment History**.

---

## Testing & Reproducibility

### Automated Tests & Build
```powershell
# Backend unit, integration, integrity, and replay tests
cd backend
.\.venv\Scripts\python.exe -m pytest -v app\tests

# Frontend production build & Vitest suite
cd frontend
npm run build
npm test
```

### Phase 4 offline experiment learning

In **AI Optimization Copilot**, leave **Search method** on **Automatic** to use local history. With no compatible evidence the original heuristic and budget split apply. To create paired controls, use Greedy and Genetic algorithm with matching settings and the same seed, then repeat with a different seed. Switch back to Automatic to inspect the supporting cases. Uncheck **Use local experiment history** for the original policy. Runs are saved locally in either mode.

[Phase 4 implementation, verification and limitations](docs/nee_v2_phase4/NEE_PHASE4_CHATGPT_HANDOVER.md) describes the compatibility checks and the mixed results of the [21-run behavioral check](experiments/nee_v2_phase4_history/runs.json). The check can be repeated without changing the application database or previous experiments.

```powershell
backend/.venv/Scripts/python.exe -B scripts/phase4_history_smoke.py
```

### Browser acceptance

From the repository root, after the frontend build, install the optional development dependency and run the suite.

```powershell
uv pip install --python backend/.venv/Scripts/python.exe -r backend/requirements-browser.txt
backend/.venv/Scripts/python.exe -B scripts/browser_validation.py
```

The runner uses installed Chrome on Windows or a Playwright Chromium installation. It serves the production bundle from `frontend/dist` with a temporary local API and database. See the [Phase 3.5 verification report](docs/nee_v2_phase3_5/VERIFICATION.md) for coverage, constraints and reproducibility.

### Benchmark & Experiment Replay

The original experiment files record an earlier implementation. Run the legacy regeneration commands only in a separate working copy. They can overwrite historical artifacts. Corrected mutation weights, cache identity and fitness accounting can change new results.

```powershell
# Verify integrity & cluster-level statistics of existing 450-run benchmark
backend\.venv\Scripts\python.exe scripts\phase4_statistical_and_integrity.py

# Reproduce an individual run bit-for-bit
backend\.venv\Scripts\python.exe scripts\reproduce_experiment.py --topology datacenter_04 --method greedy --seed 204

# Re-run full 30-topology (450-run) checkpointed benchmark, plots, and stats
backend\.venv\Scripts\python.exe -u scripts\phase3_benchmark.py
backend\.venv\Scripts\python.exe scripts\generate_phase3_plots.py
backend\.venv\Scripts\python.exe scripts\phase4_statistical_and_integrity.py

# Re-run adversarial fitness & 24-to-300 node scalability benchmarks
backend\.venv\Scripts\python.exe -u scripts\adversarial_and_scalability.py
backend\.venv\Scripts\python.exe -u scripts\phase3_scalability.py
```

### Documentation Index
- [Technical Project Report](docs/TECHNICAL_REPORT.md)
- [Scientific Validation & Browser Report](docs/VALIDATION_REPORT.md)
- [System Architecture](docs/ARCHITECTURE.md)
- [Algorithms, Simulation & Fitness Math](docs/ALGORITHMS.md)
- [REST API Reference](docs/API.md)
- [Experimental Methodology & Datasets](docs/EXPERIMENTS.md)
- [Windows 11 & Optional WSL2 Mininet Setup](docs/WINDOWS_SETUP.md)

---

## Known Limitations

- **Graph Flow Simulation vs. Packet Emulation**: NEE models steady-state capacity-constrained flows and M/M/1-inspired congestion estimates; it does not simulate packet-level TCP dynamics or BGP/OSPF convergence timers (use optional WSL2 Mininet for packet-level verification).
- **Synthetic Benchmark Parameters**: Sample and generated topology costs, reliabilities, and demands are synthetic datasets.
- **Benchmark Scope**: The 30-topology statistical comparison was conducted at a `100`-evaluation budget on `8–20` node networks; results do not claim universal superiority of any optimization method across larger budgets or graphs.
- **Optional Playwright Validation Dependency**: `scripts/browser_validation.py` and `scripts/capture_screenshots.py` require `playwright` (installed separately from `backend/requirements.txt` so runtime dependencies remain lightweight).
