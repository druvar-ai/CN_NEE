# System Architecture

## Overview

Network Evolution Engine (NEE) follows a modular three-tier architecture designed for clean separation between graph domain logic, asynchronous job orchestration, persistent storage, and interactive visualization.

```
┌──────────────────────────────────────────────────────────────────────┐
│                  Frontend (React + TypeScript + Vite)                │
│  Overview · Designer (React Flow) · Analysis · Simulation · Failures │
│  Evolution Engine · Comparison · Experiment History · Settings       │
└───────────────────────────────┬──────────────────────────────────────┘
                                │ REST JSON (/api/*)
┌───────────────────────────────▼──────────────────────────────────────┐
│                     Backend API (FastAPI + Pydantic)                 │
│  topology_routes · analysis_routes · simulation_routes               │
│  optimization_routes (background thread jobs) · experiment_routes    │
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
│  topologies · nodes · links · traffic_demands · failure_scenarios    │
│  optimization_jobs · optimization_results · experiments · metrics    │
└──────────────────────────────────────────────────────────────────────┘
```

## Module Responsibilities

### Backend (`backend/app/`)
- `config.py`: Environment-driven settings (`NEE_*` variables) including CORS restrictions, database URL, and input-size safety bounds (`max_nodes`, `max_links`, `max_demands`, `max_optimization_evaluations`).
- `database.py`: SQLAlchemy engine with SQLite `PRAGMA foreign_keys=ON` and `WAL` mode for safe concurrent reads during background optimization jobs.
- `models/`: Normalized relational tables for topologies, nodes, links, traffic demands, failure scenarios, optimization jobs/results, and saved experiments.
- `services/topology_manager.py`: Validates graph invariants (no self-loops, duplicate-link rejection, valid capacities/latencies) and converts DB records to lightweight `InMemoryTopology` / `NetworkX` structures for fast evaluation.
- `services/network_analyzer.py`: Computes structural graph metrics using latency-weighted shortest paths.
- `services/traffic_engine.py` & `services/simulation_engine.py`: Executes reproducible priority-ordered, capacity-enforced flow allocation.
- `services/failure_engine.py`: Mutates cloned topologies under single/multi-node, single/multi-link, bandwidth degradation, traffic surge, latency spike, and combined scenarios.
- `services/fitness_engine.py`: Separates hard feasibility constraints from normalized `[0, 1]` soft objectives and provides `nsga2_pareto_ranks` as a multi-objective Pareto extension point.
- `services/evolution_engine.py`: Implements Genetic Algorithm, Random Search, and Greedy Optimization using a shared signature evaluation cache and deterministic random seeds.
- `services/recommendation_engine.py`: Diffs initial vs. optimized topologies and generates factual explanations backed by computed metrics.

### Frontend (`frontend/src/`)
- `components/TopologyGraph.tsx`: React Flow v12 interactive canvas with device-type nodes, SPOF/critical badges, utilization/failure/recommendation link color encoding, drag-to-reposition, and handle-to-handle link creation.
- `pages/*`: 9 dedicated views mapped to live backend endpoints, including live polling on background optimization jobs and side-by-side topology comparison.
