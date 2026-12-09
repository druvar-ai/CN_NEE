# Network Evolution Engine (NEE) — Technical Project Report

## 1. Problem Statement
Conventional computer network protocols such as RIP, OSPF, and BGP optimize **packet forwarding** across a *fixed* physical or logical topology. When a network suffers from single points of failure (articulation points or bridge links), asymmetric bandwidth bottlenecks, or insufficient path diversity, routing protocols alone cannot eliminate structural outages or physical capacity exhaustion. The Network Evolution Engine (NEE) addresses the **topological design and upgrade problem**: given an initial network graph, traffic demand matrix, infrastructure budget, and failure scenarios, automatically discover valid structural modifications (link additions, capacity upgrades/right-sizing, and redundant bypasses) that jointly optimize latency, failure resilience, reliability, bandwidth headroom, and capital cost.

## 2. Motivation
Real-world campus, enterprise, and data-center networks evolve incrementally and frequently accumulate brittle single-link dependencies or congested aggregation links. Manual what-if redesign does not scale when structural redundancy, routing congestion, failure impact, and capital cost interact nonlinearly. NEE integrates graph theory, deterministic capacity-constrained flow simulation, failure-injection stress testing, and evolutionary search inside an interactive engineering dashboard while clearly distinguishing graph-level simulation from packet-level network emulation.

## 3. System Architecture
NEE is structured as a modular three-tier system running natively on Windows 11:
- **Presentation Tier (`frontend/`)**: React 18, TypeScript, Vite (with route-level `React.lazy` code splitting), Tailwind CSS, React Flow v12 (`@xyflow/react`) for interactive topology graphs, Recharts for telemetry charts, and Lucide icons across 9 workspace views.
- **API & Orchestration Tier (`backend/app/api/`)**: FastAPI REST service with Pydantic v2 request/response validation, CORS restrictions, structured logging, non-blocking background optimization threads with live polling and safe cancellation, and OpenAPI docs.
- **Domain & Persistence Tier (`backend/app/services/`, `models/`)**: NetworkX graph services (`TopologyManager`, `NetworkAnalyzer`, `SimulationEngine`, `FailureEngine`, `FitnessEngine`, `EvolutionEngine`, `RecommendationEngine`) backed by SQLite via SQLAlchemy 2.0 ORM (`PRAGMA foreign_keys=ON`, WAL mode).

## 4. Graph Representation
Networks are modeled as undirected or directed graphs $G = (V, E)$:
- **Nodes ($v \in V$)**: `node_id`, `name`, `device_type` $\in \{\text{Router}, \text{Switch}, \text{Server}, \text{Gateway}, \text{Host}\}$, `processing_capacity_mbps`, `status` (`active`, `failed`, `maintenance`), `cost`, `location`, and 2D layout coordinates `(x, y)`.
- **Links ($e \in E$)**: `link_id`, `source`, `target`, `bandwidth_mbps`, `latency_ms`, `cost`, `reliability` $\in (0, 1]$, and `status`. Self-loops, missing endpoints, and duplicate edges are rejected by `TopologyManager`.
- **Traffic Demands ($d \in D$)**: `demand_id`, `source`, `destination`, `bandwidth_mbps`, `priority` (`high`, `medium`, `low`), `packet_size_bytes`, and `volume_gb`.

## 5. Network Analysis Methods
`NetworkAnalyzer` computes structural metrics strictly on the active subgraph using `latency_ms` as edge weight (never treating hop count as equivalent to latency):
- **Centralities**: Degree centrality, latency-weighted betweenness centrality (node and edge), and latency-weighted closeness centrality.
- **Vulnerability Detection**: Articulation points (`nx.articulation_points`), bridge edges (`nx.bridges`), connected components, and low-degree stub nodes.
- **Connectivity & Path Diversity**: Algebraic connectivity (Fiedler value $\lambda_2$ computed directly from the graph Laplacian via `numpy.linalg.eigvalsh`), global minimum edge cut (`nx.edge_connectivity`), weighted latency diameter, average shortest-path latency, and edge/node-disjoint alternative path counts.

## 6. Traffic Simulation Model
`SimulationEngine` implements a deterministic, reproducible capacity-enforced flow-allocation model (explicitly labeled as a steady-state graph flow model, *not* packet-level discrete-event or Mininet emulation):
- Demands are sorted deterministically by priority (`high` $\rightarrow$ `medium` $\rightarrow$ `low`, tie-broken by `demand_id`).
- Supports three routing strategies: `shortest_latency`, `ecmp` (splitting across near-equal latency paths within $15\% + 0.5\text{ ms}$), and `capacity_aware` (iterative residual-graph Dijkstra weighted by $\text{latency\_ms} \cdot (1 + 3\rho^2)$ with path splitting up to 4 rounds).
- **Capacity & Latency Separation**: Both link bandwidth and node processing capacities are strictly enforced; unserved flow is recorded as `unmet_mbps`. End-to-end latency separates base propagation `latency_ms` from bounded M/M/1-inspired queuing delay estimates:
  $$\text{delay}_{\text{queue}}(\rho) = \begin{cases} q \cdot \frac{\rho}{1 - \rho}, & \rho < 0.98 \\ q \cdot 49 + (\rho - 0.98) \cdot 120, & \rho \ge 0.98 \end{cases}$$

## 7. Failure Simulation
`FailureEngine` executes systematic single-link failure sweeps (bounded by `max_systematic_scenarios`) and custom fault scenarios across 8 failure types (`single_node`, `single_link`, `multi_node`, `multi_link`, `bandwidth_reduction`, `traffic_surge`, `latency_increase`, `combined`). For each scenario, it computes post-failure graph connectivity, reachable/unreachable endpoint pairs, delivered vs. unserved Mbps, average latency, maximum link utilization, and performance degradation percentage relative to baseline. Failover latency deltas represent simulated steady-state rerouting rather than physical protocol convergence timers.

## 8. Fitness Function and Constraints
`FitnessEngine` separates **hard feasibility constraints** from five normalized soft objectives $\in [0, 1]$:
- **Hard Constraints**: Valid graph structure, `bandwidth_mbps >= min_link_bandwidth_mbps`, demand-pair and full graph connectivity, `total_cost <= max_budget`, `delivery_ratio >= min_delivery_ratio`, and optional redundancy bounds (`max_articulation_points`, `require_two_edge_connected`). Infeasible candidates receive `feasible = False` and a strict penalty (`0.35 * weighted - 0.05 * violations`) so feasible topologies always outrank infeasible ones.
- **Soft Objectives** (default weights $0.25, 0.25, 0.20, 0.15, 0.15$):
  1. `performance_score`: $0.55 \cdot \text{delivery\_ratio} + 0.45 \cdot \frac{L_{\text{ref}}}{L_{\text{ref}} + L_{\text{e2e}}}$
  2. `resilience_score`: $0.50 \cdot \overline{D}_{\text{fail}} + 0.30 \cdot D_{\text{worst}} + 0.20 \cdot F_{\text{connected}}$
  3. `reliability_score`: Bridge/AP ratios normalized by spanning-tree size `max(N - 1, 1)` and node count `N`, combined with mean link reliability and scaled by a connectivity penalty so fragmenting a graph never inflates reliability.
  4. `bandwidth_efficiency_score`: Combines maximum link headroom and top-3 loaded links' headroom minus overload penalties, scaled by `delivery_ratio` so dropping flows never inflates efficiency.
  5. `cost_efficiency_score`: Normalized against budget ceiling `max_budget`.
- `nsga2_pareto_ranks` provides a non-dominated sorting extension point for multi-objective Pareto ranking.

## 9. Genetic Algorithm
`EvolutionEngine._run_ga` initializes a seeded population from the baseline plus 1–2 mutation variants, preserves the top `elite_count` candidates, selects parents via tournament selection ($k = 3$), optionally applies connectivity-repaired edge-set crossover, and applies 6 topology mutations (`add_link`, `remove_link`, `rewire_link`, `increase_capacity`, `decrease_capacity`, `add_redundancy`). Symmetric affine link-capacity pricing prevents cost drift across upgrade/downgrade cycles, and signature caching prevents redundant re-evaluations.

## 10. Greedy Optimization
`EvolutionEngine._run_greedy` performs iterative local hill-climbing over a structured domain neighborhood at each step: adding redundancy links targeting articulation points/bridges, upgrading the top-3 highest-utilization links, and right-sizing or removing the lowest-utilization links. It accepts the best feasible improving neighbor until a local optimum or evaluation budget is reached.

## 11. Random Search Baseline
`EvolutionEngine._run_random_search` samples candidate topologies by applying 1–3 random valid mutations to the initial topology under identical fitness evaluations, hard constraints, and evaluation budgets.

## 12. Experimental Methodology
To prevent cherry-picking and pseudoreplication:
- **Generalized Topology Suite**: 30 distinct synthetic topologies (10 Campus, 10 Enterprise, 10 Data-Center; `8–20` nodes) generated deterministically in [scripts/topology_generators.py](../scripts/topology_generators.py).
- **Repeated Seeded Runs**: 5 independent seeds (`201..205`) per topology × 3 algorithms = **450 runs** (`150` per algorithm) under identical `100`-evaluation budgets, tracking exact best-so-far feasible fitness at `[10, 20, 40, 60, 80, 100]` evaluations.
- **Clustered Statistical Inference**: Repeated seeds within a topology are clustered. Per-topology seed averages ($N = 10$ topologies/category, $N = 30$ overall) are analyzed with paired Wilcoxon signed-rank tests, Student-$t$ CIs (`df = 9`, `df = 29`), `10,000`-resample cluster bootstrap 95% CIs, Cohen's $d_z$, rank-biserial $r$, and Holm-Bonferroni correction ([scripts/phase4_statistical_and_integrity.py](../scripts/phase4_statistical_and_integrity.py)).

## 13. Statistical Results
At a `100`-evaluation budget across the 30 independent topology clusters:
- **Overall Cluster Means [Cluster Bootstrap 95% CI]**:
  - Greedy Optimization: **0.7802** `[0.7609, 0.7977]` (`99.33%` feasibility)
  - Genetic Algorithm: **0.7522** `[0.7235, 0.7764]` (`98.00%` feasibility)
  - Random Search: **0.5348** `[0.4586, 0.6033]` (`76.67%` feasibility; collapses to `36.0%` on Data-Center fabrics)
- **Topology-Level Paired Comparisons ($N=30$, Holm-Bonferroni corrected)**:
  - `Greedy` outperformed `GA` on `27/30` topologies (mean $\Delta = +0.0280$, cluster boot CI `[+0.0169, +0.0415]`, $d_z = +0.806$, $r = +0.910$, $p_{\text{holm}} = 1.42 \times 10^{-5}$), while `GA` outperformed `Greedy` on `3/30` topologies.
  - Both `Greedy` and `GA` outperformed `Random Search` on `30/30` topologies ($r = +1.000$, $p_{\text{holm}} = 5.48 \times 10^{-6}$).
- These results support Greedy's strength on small-to-medium topologies under tight `100`-evaluation budgets; they do **not** claim universal superiority across larger search spaces or higher evaluation budgets.

## 14. Scalability
Tested across synthetic Watts-Strogatz graphs from `24` to `300` nodes (`48` to `600` edges) under identical settings (`pop = 8, gens = 5, max_failure_scenarios = 8`):
- Analysis scales from `13.5 ms` (`24` nodes) to `1012.2 ms` (`300` nodes).
- Single flow simulation scales from `1.0 ms` (`24` nodes) to `59.9 ms` (`300` nodes).
- Single fitness evaluation (`1 + 8` flow simulations + fast structural check) scales from `63.5 ms` (`24` nodes) to `3605.7 ms` (`300` nodes); a `33`-eval GA run at `300` nodes completed in `23.676s` with `9.98 MB` single-evaluation peak traced memory.

## 15. Limitations
1. **Deterministic Flow Model vs. Packet Emulation**: Does not simulate TCP congestion-window dynamics, packet drops/retransmissions, microbursts, or routing protocol convergence timers; Mininet in WSL2 remains optional and manual.
2. **Synthetic Datasets & Parameters**: Link reliabilities, infrastructure costs, and traffic matrices in sample and generated topologies are synthetic engineering benchmarks.
3. **Evaluation Budget Regime**: Benchmark comparisons were conducted at `100` evaluations on `8–20` node topologies; behavior on larger topologies (`100+` nodes) with `1,000+` evaluation budgets was not exhaustively benchmarked across all 30 topologies due to compute time.
4. **Windows Port 8000 Conflict Handling**: On systems where Windows `svchost` binds port `8000`, `start.bat` automatically selects a free port in `8000–8019`.

## 16. Future Work
1. Interactive Pareto front visualization in the frontend using the `nsga2_pareto_ranks` extension point in `fitness_engine.py`.
2. Parallel/multiprocess fitness evaluation for `150–300+` node topologies and larger evaluation budgets (`1,000+` evaluations).
3. Automated Mininet `TCLink` topology-export script and WSL2 verification runner for packet-level `ping`/`iperf3` cross-validation.
4. Multi-period diurnal traffic demand matrices and stochastic link-failure Monte Carlo suites.
