# NEE Technical Handover Document (for External AI Architect / ChatGPT)

This is a self-contained technical briefing of the **Network Evolution Engine (NEE)** repository (`D:\coding\clg\CN_NEE`, branch `main`, commit `8716289749ec890dac0eded4067ed70e2b651af7`). It was produced by an independent read-only code and artifact audit.

---

## 1. What the Project Already Is (Do NOT Rebuild These)

NEE is a complete full-stack academic Computer Networks platform that evolves **network topologies** (not just routing tables) to jointly optimize latency, failure resilience, reliability, bandwidth headroom, and capital cost.

- **Backend** (`backend/app/`): Python 3.12 (pinned), FastAPI `0.115.6`, NetworkX `3.4.2`, NumPy `2.2.1`, Pandas `2.2.3`, Pydantic `2.10.4`, SQLAlchemy `2.0.36`, SQLite (WAL + `PRAGMA foreign_keys=ON`).
  - `TopologyManager` (`topology_manager.py`, 783 LOC): Full CRUD, import/export, validation (no self-loops, duplicates, missing endpoints, size limits), `InMemoryTopology` snapshot dataclasses for fast GA evaluations.
  - `NetworkAnalyzer` (`network_analyzer.py`, 338 LOC): Degree/betweenness/closeness centralities (weighted by `latency_ms`), articulation points (SPOFs), bridges, connected components, Fiedler value ($\lambda_2$ via NumPy Laplacian), min edge cut, weighted diameter, edge/node-disjoint alternative paths.
  - `SimulationEngine` (`simulation_engine.py`, 385 LOC) + `traffic_engine.py`: Deterministic, priority-ordered, capacity-enforced steady-state flow simulation with `shortest_latency`, `ecmp`, and `capacity_aware` (iterative residual-graph Dijkstra weighted by `latency * (1 + 3*util^2)`), plus bounded M/M/1-inspired queuing delay. Explicitly labeled as a graph flow model (not packet-level/Mininet).
  - `FailureEngine` (`failure_engine.py`, 219 LOC): 8 failure types (`single_node`, `single_link`, `multi_node`, `multi_link`, `bandwidth_reduction`, `traffic_surge`, `latency_increase`, `combined`) + systematic single-link sweeps.
  - `FitnessEngine` (`fitness_engine.py`, 286 LOC): Strict separation of **hard feasibility constraints** from **5 normalized `[0, 1]` soft objectives** (`performance`, `resilience`, `reliability`, `bandwidth_efficiency`, `cost_efficiency`; default weights `0.25, 0.25, 0.20, 0.15, 0.15`). Infeasible candidates receive penalized fitness (`0.35 * weighted - 0.05 * violations`) and are strictly outranked by `_rank_key = (1 if feasible else 0, weighted_fitness)`. Also contains an **unused** `nsga2_pareto_ranks()` helper.
  - `EvolutionEngine` (`evolution_engine.py`, 862 LOC): Seeded Genetic Algorithm (tournament selection, elitism, connectivity-repaired edge-set crossover, 6 mutations: add_link, add_redundancy, remove_link, rewire_link, increase_capacity, decrease_capacity), domain-aware Greedy hill-climbing, Random Search baseline, signature memoization cache, and 3-method equal-budget comparison.
  - `RecommendationEngine` (`recommendation_engine.py`, 224 LOC): Deterministic rule-based diffing engine comparing initial vs optimized topologies with metric deltas, cost deltas, and trade-offs.
  - **9 SQLite ORM tables**: `topologies`, `nodes`, `links`, `traffic_demands`, `failure_scenarios`, `optimization_jobs`, `optimization_results`, `experiments`, `experiment_metrics`.
  - **API groups**: `/api/health`, `/api/topology/*`, `/api/analysis/{id}`, `/api/simulation/{id}` (+ `/failures`), `/api/optimization` (async thread POST, GET, cancel, synchronous `/compare`), `/api/experiments`.
- **Frontend** (`frontend/src/`): React `18.3.1`, TypeScript `5.6.3`, Vite `6.0.7`, Tailwind CSS `3.4.17`, React Flow (`@xyflow/react` `12.3.6`), Recharts `2.15.0`.
  - **9 lazy-loaded pages**: Overview, Topology Designer, Network Analysis, Traffic Simulation, Failure Laboratory, Evolution Engine, Optimization Comparison, Experiment History, Settings.
- **Verified Benchmarks** (`experiments/`): Independently recalculated from raw CSVs; all 6 SHA-256 hashes match `phase4_experiment_manifest.json`.
  - **30 synthetic topologies** (10 Campus, 10 Enterprise, 10 Data-Center; 8–20 nodes) × 5 seeds × 3 algorithms = **450 runs**, **2,700 checkpoints** at `100`-evaluation budget.
  - Overall cluster means: **Greedy `0.7802`** (`99.33%` feas) > **GA `0.7522`** (`98.00%` feas) > **Random Search `0.5348`** (`76.67%` feas). Greedy beat GA on **27/30** topologies (Holm-adjusted Wilcoxon $p = 1.42 \times 10^{-5}$).
  - Scalability CSV shows 24–300 nodes (`3605.7 ms`/eval and `23.676s` for 33-eval GA at 300 nodes).

---

## 2. CRITICAL: Current AI Capability & Gap

- **Does an autonomous AI orchestration agent exist?** **NO.**
- **Existing intelligence**: Evolutionary computation (GA), heuristic domain-aware search (Greedy), and rule-based post-run explanations (`RecommendationEngine`).
- **Missing**: Zero LLMs, zero ML/RL libraries, zero natural-language goal parsing, zero automated algorithm selection, zero adaptive hyperparameter tuning or retry on failure/infeasibility, zero learning from past experiments, zero single-command end-to-end orchestration UI.
- **Audit AI Maturity Level**: **Level 2** (*Intelligent or evolutionary optimization*) on the 0–5 custom scale.
- **Faculty Requirement Risk**: If the faculty interprets "AI" strictly as *autonomous/semi-autonomous intelligent workflow orchestration*, the project is currently **incomplete** on that criterion (~35% rubric estimate).

---

## 3. Concrete Bugs & Environment Issues Found

1. **Mutation weight shuffle bug** (`backend/app/services/evolution_engine.py#L204-L212`): `rng.shuffle(ops)` shuffles operator names **without** shuffling `weights = [0.22, 0.25, 0.22, 0.11, 0.12, 0.08]`, randomly decoupling mutation probabilities on every call.
2. **`start.bat` Python 3.12 detection issue**: `py -3.12` fails on this host even though `Astral/CPython3.12.14` exists, falling back to Python `3.14.0` (potential wheel incompatibilities with pinned `numpy==2.2.1` / `pandas==2.2.3`).
3. **Clean clone / unverified runtime**: `backend/.venv` and `frontend/node_modules` are not present, so `pytest`, `tsc`, `vitest`, and `vite build` were not executed in this audit (historical results in `docs/VALIDATION_REPORT.md` were not re-run).
4. **Synchronous `/api/optimization/compare`**: Runs in-request and can timeout on large budgets/repeats; background optimization threads in `/api/optimization` have no concurrency cap or restart recovery.
5. **Minor `progress_cb` denominator**: Passes `req.generations` even when `max_evaluations` allows `gen > req.generations`.
6. **Unused `nsga2_pareto_ranks()`**: Ready to wire into API/UI for Pareto-front visualization.

---

## 4. Recommended Next Phase (Do Not Over-Engineer)

Build a **Level 3–4 Hybrid Intelligent Network Optimization Agent** *on top of* the existing validated services — do **not** rewrite `NetworkAnalyzer`, `SimulationEngine`, `FailureEngine`, `FitnessEngine`, or `EvolutionEngine`.

**Recommended Architecture:**
1. **`AgentOrchestrator` (`backend/app/services/agent_orchestrator.py`)** — Deterministic state machine:
   - `ANALYZE` → `DIAGNOSE` (extract SPOFs, bridges, bottlenecks, density, graph size)
   - `PLAN & SELECT_STRATEGY` (choose `greedy` for tight budgets/small-medium graphs, `genetic_algorithm` for larger budgets/complex multi-objective, or `hybrid` Greedy warm-start → GA exploration)
   - `CONFIGURE` (auto-size population, generations, failure suite, budget multiplier, routing strategy)
   - `EXECUTE` (call `EvolutionEngine.run_optimization`)
   - `ADAPT_OR_RETRY` (if infeasible or stalled, relax/escalate budget, switch strategy, retry up to $K$ bounded attempts)
   - `VALIDATE & EXPLAIN` (re-run analysis/sim/failure suite on winning topology, invoke `RecommendationEngine`)
   - `REPORT` (produce unified Markdown/JSON assessment report + full reasoning trace)
2. **Persistence**: Store `agent_runs` and `agent_steps` in SQLite (or link to `optimization_jobs`).
3. **API**: `POST /api/agent/run`, `GET /api/agent/runs/{id}`.
4. **Frontend**: Single-command **"AI Optimization Copilot"** page/panel showing natural-language/preset goal input, live step trace, decision rationale, before/after topology diff, and report export.
5. **Optional LLM Adapter** (`NEE_LLM_PROVIDER=none` by default): Allows optional natural-language goal parsing and executive summaries strictly via **tool calling** into validated backend services — zero hallucinated metrics, 100% functional offline without an API key.
6. **Fix the 2 quick wins first**: Fix `rng.shuffle(ops)` bug in `evolution_engine.py`, set up Python 3.12 venv + `npm ci`, and re-run `pytest`, `tsc`, `vitest`, and `vite build`.

---

## 5. Questions for ChatGPT to Plan the Next Implementation Prompt

1. Should the new AI Orchestrator be **100% offline deterministic + rule-based adaptive** (zero external API keys, guaranteed reliable viva demo) or include an **optional LLM tool-calling wrapper**?
2. Should `hybrid` mode (**Greedy seed → GA refinement**) be added as a 4th optimization method, and should `nsga2_pareto_ranks` be surfaced as a Pareto chart in the same phase?
3. What minimal acceptance tests and live demo script should verify the agent before faculty submission?
