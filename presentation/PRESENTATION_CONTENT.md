# Network Evolution Engine (NEE) — Presentation Content & Traceability

All numerical claims and implementation details in `NEE_Final_Project_Presentation.pptx` are traced directly to repository source files, screenshots, and Phase 3/4 CSV artifacts.


---

## Slide 01: Title — Network Evolution Engine

- Full-stack topology optimization platform
- 4 domain pillars & validation scale

**Repository Sources:** `README.md`, `docs/TECHNICAL_REPORT.md`

**Speaker Notes:**

> What this slide means: Introduces the Network Evolution Engine (NEE), a full-stack engineering platform for automated topology design.
> What to say: Good morning/afternoon. Our project is the Network Evolution Engine (NEE). Unlike traditional routing protocols that find paths on a fixed graph, NEE analyzes and evolves the network topology itself to improve resilience, latency, and cost efficiency.
> Key technical points: Built natively for Windows 11 with FastAPI, NetworkX, SQLite, and React/React Flow; validated across 30 distinct topologies (450 runs) and up to 300 nodes.
> Likely Q&A: Q: Is this a packet simulator like NS-3? A: No—NEE uses a deterministic steady-state capacity-constrained graph-flow model, while optional WSL2 Mininet verification is documented separately.


---

## Slide 02: Problem Statement

- Routing vs topology optimization contrast
- Campus SPOF/bridge illustration

**Repository Sources:** `docs/TECHNICAL_REPORT.md`, `docs/screenshots/comparison.png`

**Speaker Notes:**

> What this slide means: Explains the fundamental difference between routing on a fixed graph and evolving the graph structure itself.
> What to say: Routing protocols like OSPF find the shortest path over existing links. But if a router or link is a single point of failure—like bridge L6 to SW3—routing cannot heal a partition. NEE changes the topology itself by adding strategic bypasses and upgrading overloaded links.
> Key technical points: On our Campus sample, NEE eliminated both articulation points (R1, R2), reduced average estimated latency from 184.2 ms to 11.9 ms, and raised worst-case failure delivery from 52.9% to 90.8%.
> Likely Q&A: Q: Does NEE replace OSPF? A: No—NEE is a design-time/planning optimization framework that outputs a stronger topology over which routing protocols operate.


---

## Slide 03: Motivation & Existing System Limitations

- 4 gaps in existing tools
- Need for fast constrained topology search

**Repository Sources:** `README.md`, `docs/TECHNICAL_REPORT.md`, `docs/WINDOWS_SETUP.md`

**Speaker Notes:**

> What this slide means: Summarizes the four engineering gaps motivating NEE.
> What to say: Existing tools fall into four traps: routing protocols assume a fixed graph, monitoring dashboards only observe problems passively, naive optimizers can game unconstrained scores by dropping endpoints, and full packet emulators are too slow to evaluate hundreds of topology candidates during search.
> Key technical points: Highlights why NEE enforces hard constraints separately from normalized objectives and compares against Greedy and Random Search.
> Likely Q&A: Q: Why not use Mininet inside the fitness loop? A: Booting virtual switches for 100+ candidates would take hours and fails natively on Windows 11; deterministic flow allocation runs in milliseconds per evaluation.


---

## Slide 04: Proposed System & Objectives

- 5-stage closed-loop pipeline
- Engineering & scientific objectives

**Repository Sources:** `README.md`, `backend/app/services/`

**Speaker Notes:**

> What this slide means: Presents NEE's end-to-end closed-loop workflow and its dual engineering + scientific objectives.
> What to say: NEE operates as a five-stage pipeline: it validates a topology, runs graph analysis, simulates traffic and failures, searches for improved feasible designs using evolutionary or baseline algorithms, and explains every recommended change with exact before/after metrics.
> Key technical points: Notice that explainability and scientific benchmarking against baselines are first-class requirements, not afterthoughts.
> Likely Q&A: Q: Can users adjust priorities between cost and resilience? A: Yes, all five objective weights and hard constraints are configurable via both UI and REST API.


---

## Slide 05: System Architecture

- 3-tier architecture matching codebase
- Background threading + SQLite WAL

**Repository Sources:** `docs/ARCHITECTURE.md`, `backend/app/main.py`, `frontend/src/App.tsx`

**Speaker Notes:**

> What this slide means: Shows the actual modular codebase structure across frontend, API, domain services, and SQLite.
> What to say: NEE uses a clean three-tier architecture. The React frontend communicates via REST JSON with FastAPI. Long-running evolutionary optimizations execute in background threads with isolated SQLAlchemy sessions and SQLite WAL mode so polling never blocks the UI.
> Key technical points: Route-level code splitting keeps initial JS at 11.9 KB; FastAPI enforces input limits (max 200 nodes, 1000 links via config.py) on API calls.
> Likely Q&A: Q: Why use polling instead of WebSockets? A: Polling every 600ms is simpler, stateless across restarts, and reliable on Windows without WebSocket proxy issues.


---

## Slide 06: Technology Stack

- Exact pinned backend & frontend versions
- Windows 11 native + optional WSL2 Mininet

**Repository Sources:** `backend/requirements.txt`, `frontend/package.json`, `start.bat`

**Speaker Notes:**

> What this slide means: Lists the exact pinned libraries from requirements.txt and package.json.
> What to say: Every package on this slide is directly pinned in backend/requirements.txt or frontend/package.json. Notice we run natively on Windows 11 without requiring WSL or admin rights, while documenting WSL2 Mininet as an optional validation step.
> Key technical points: Custom GA implementation in evolution_engine.py avoids external DEAP version friction on Python 3.12+ and gives exact control over signature caching and checkpointing.
> Likely Q&A: Q: Why use NumPy directly for Fiedler algebraic connectivity? A: NetworkX's algebraic_connectivity requires SciPy; computing eigvalsh on the graph Laplacian via NumPy avoids a heavy SciPy dependency and runs in ~15 ms even at 300 nodes.


---

## Slide 07: Network Graph Representation

- Exact Node, Link, Demand schemas
- Structural invariants & InMemoryTopology

**Repository Sources:** `backend/app/schemas/topology.py`, `backend/app/services/topology_manager.py`

**Speaker Notes:**

> What this slide means: Details the exact Pydantic/SQLAlchemy/NetworkX graph data model from schemas/topology.py and topology_manager.py.
> What to say: Each topology is stored relationally in SQLite and converted to a lightweight InMemoryTopology and NetworkX graph for fast evaluation. Notice that links enforce bandwidth capacity, propagation latency, cost, and synthetic reliability, while TopologyManager rejects self-loops, missing endpoints, and duplicate links.
> Key technical points: Cascading deletion removes attached links and traffic demands cleanly when a node is deleted; coordinates (x, y) persist across React Flow drags.
> Likely Q&A: Q: Does NEE support directed asymmetric links? A: Yes, TopologyModel has an is_directed boolean flag that switches between nx.Graph and nx.DiGraph.


---

## Slide 08: Network Analysis Engine

- Latency-weighted centralities, APs, bridges, Fiedler value
- Verified Campus metrics & fast-mode split

**Repository Sources:** `backend/app/services/network_analyzer.py`, `docs/screenshots/analysis.png`

**Speaker Notes:**

> What this slide means: Explains the graph-theoretic metrics in NetworkAnalyzer and how we optimized it for inner-loop fitness speed.
> What to say: NetworkAnalyzer evaluates the active subgraph using Dijkstra weighted by latency_ms—never equating hop count with latency. It flags articulation points, bridge links, edge-disjoint path counts, and computes Fiedler algebraic connectivity using NumPy.
> Key technical points: During scalability auditing, we split heavy UI metrics (all-pairs centrality and disjoint-path max-flow) from the fast structural check needed inside GA evaluations, speeding up N=75 optimization to under 5 seconds.
> Likely Q&A: Q: What does a Fiedler value of 0 mean? A: An algebraic connectivity of 0 indicates a disconnected graph; higher positive values reflect stronger global structural cohesion.


---

## Slide 09: Traffic Simulation & Failure Modeling

- 3 routing strategies & capacity enforcement
- M/M/1 delay formula & 8 failure modes

**Repository Sources:** `backend/app/services/simulation_engine.py`, `backend/app/services/traffic_engine.py`, `backend/app/services/failure_engine.py`

**Speaker Notes:**

> What this slide means: Explains the deterministic traffic flow simulator and failure injection laboratory.
> What to say: Links never silently carry infinite traffic. Demands are routed in priority order, deducting from both link bandwidth and node processing capacity. End-to-end latency explicitly separates static propagation latency from an M/M/1-inspired nonlinear queuing delay estimate. The Failure Lab applies 8 disruption types plus systematic single-link failure sweeps.
> Key technical points: capacity_aware routing penalizes utilized links quadratically (1 + 3*rho^2) and splits across up to 4 residual paths when needed.
> Likely Q&A: Q: Why cap the M/M/1 delay formula at rho = 0.98? A: Because 1/(1-rho) diverges to infinity at 100% utilization; capping with a smooth linear slope keeps fitness scores finite and monotonic.


---

## Slide 10: Optimization Engine

- GA, Greedy, Random Search mechanics
- Signature caching & affine pricing

**Repository Sources:** `backend/app/services/evolution_engine.py`, `backend/app/services/recommendation_engine.py`

**Speaker Notes:**

> What this slide means: Contrasts the three optimization algorithms implemented in EvolutionEngine.
> What to say: Rather than evaluating GA in isolation, we implemented three algorithms under a single shared evaluation framework: Genetic Algorithm, Greedy hill-climbing, and Random Search. All three share a canonical topology signature cache and symmetric affine capacity pricing.
> Key technical points: Greedy specifically inspects bypass additions around articulation points and capacity upgrades on the most congested links, making it very sample-efficient on tight evaluation budgets.
> Likely Q&A: Q: How do you ensure repeated link upgrades/downgrades don't distort cost? A: mutate_capacity uses an affine formula anchored to a fixed latency/port base plus linear per-Mbps cost.


---

## Slide 11: Fitness Function & Hard Constraints

- Exact 5 objective formulas & weights
- Hard constraints & anti-dilution fixes

**Repository Sources:** `backend/app/services/fitness_engine.py`, `experiments/adversarial_fitness_results.csv`

**Speaker Notes:**

> What this slide means: Shows the exact mathematical formulation of FitnessEngine.evaluate and how hard constraints prevent gaming.
> What to say: A common failure in topology optimizers is allowing low cost or low latency on disconnected graphs to outscore healthy networks. NEE checks feasibility separately and applies strict dominance so any feasible topology outranks any infeasible one. We also fixed two adversarial exploits we uncovered: normalizing bridges by fixed N-1 instead of edge count, and scaling reliability and bandwidth efficiency by connectivity and delivery ratio.
> Key technical points: Default weights are 0.25, 0.25, 0.20, 0.15, 0.15 (auto-normalized). nsga2_pareto_ranks is ready for Pareto ranking.
> Likely Q&A: Q: Why multiply bandwidth efficiency by delivery_ratio? A: Otherwise, deleting links to drop traffic lowers link utilization to 0% and inflates bandwidth headroom.


---

## Slide 12: Genetic Algorithm Workflow

- 6-stage GA flowchart
- 6 mutation operators & diversity stats

**Repository Sources:** `backend/app/services/evolution_engine.py`, `scripts/engineering_review.py`

**Speaker Notes:**

> What this slide means: Walks through every operator inside TopologyMutator and EvolutionEngine._run_ga.
> What to say: Our GA starts from the baseline topology plus mutated variants. At each generation, elites are preserved, parents are picked via size-3 tournament selection where feasible candidates strictly beat infeasible ones, and offspring undergo edge-set crossover with connectivity repair followed by six domain mutations.
> Key technical points: In our engineering review, add_redundancy improved fitness on 30/30 initial trials and add_link on 29/30 trials, while final population diversity stayed at 1.0 (100% unique).
> Likely Q&A: Q: Can crossover create disconnected offspring? A: After blending parent edges, the crossover operator checks nx.is_connected and repairs disconnected components using remaining parent edges.


---

## Slide 13: Dashboard: Overview & Network Analysis

- Real screenshots: overview.png & analysis.png
- Verified Campus metrics

**Repository Sources:** `docs/screenshots/overview.png`, `docs/screenshots/analysis.png`

**Speaker Notes:**

> What this slide means: Displays actual captured screenshots of the running Overview and Network Analysis pages.
> What to say: Here is the live React application running against our FastAPI backend on Windows 11. On the left, Overview displays real-time KPIs and utilization/SPOF color coding. On the right, Network Analysis highlights articulation points R1 and R2 with amber SPOF badges, red dashed bridge links, and latency-weighted centrality tables.
> Key technical points: Every metric in the UI matches the backend REST API response; verified in real Chrome with zero console or HTTP errors.
> Likely Q&A: Q: Can users edit the graph directly in the UI? A: Yes, the Topology Designer page uses React Flow for dragging nodes, drawing edges between handles, editing node/link attributes, and JSON import/export.


---

## Slide 14: Dashboard: Traffic Simulation & Evolution Engine

- Real screenshots: simulation.png & evolution.png
- Exact baseline & GA numbers

**Repository Sources:** `docs/screenshots/simulation.png`, `docs/screenshots/evolution.png`

**Speaker Notes:**

> What this slide means: Shows the Traffic Simulation and Evolution Engine views captured during a live run.
> What to say: In Traffic Simulation, notice the explicit disclaimer banner stating this is a deterministic flow model. Baseline Campus delivers 86.2% of traffic with 240 Mbps unmet and 176.68 ms estimated congestion delay. On the right, the Evolution Engine runs an 8-generation GA in 0.61 seconds, raising fitness from 0.1487 to 0.8151 and generating explainable recommendations.
> Key technical points: Each recommendation states exact computed reasons (e.g., R1 betweenness 0.429, resilience jump 0.639 → 0.967) and cost trade-offs.
> Likely Q&A: Q: Does the UI freeze while GA runs? A: No, FastAPI runs optimization in a background thread and the UI polls live generation progress with a Cancel Job button.


---

## Slide 15: Dashboard: Optimization Comparison

- Real screenshot: comparison.png
- Before/After quantitative metric deltas

**Repository Sources:** `docs/screenshots/comparison.png`

**Speaker Notes:**

> What this slide means: Highlights the side-by-side comparison screen after optimizing the Small Campus Network.
> What to say: This Comparison view places the original and evolved topologies side by side, highlighting newly added bypass links in cyan. For a +1,958 unit capital investment—well within the 1.6× budget cap—average latency fell from 184 ms to 11.9 ms, peak link utilization dropped from 100% to 68%, SPOFs dropped to zero, and worst-case single-link failure delivery jumped from 52.9% to 90.8%.
> Key technical points: Also includes an integrated Random vs. Greedy vs. GA benchmark panel on the same page.
> Likely Q&A: Q: How do we know cost didn't explode? A: Hard budget constraints cap total cost at 1.6x baseline (31,952 units), and the optimized cost is 21,928 units.


---

## Slide 16: Experimental Methodology

- 30 topologies x 5 seeds = 450 runs, 2,700 checkpoints
- Topology-cluster aggregation & manifest

**Repository Sources:** `scripts/phase3_benchmark.py`, `scripts/phase4_statistical_and_integrity.py`, `experiments/phase4_experiment_manifest.json`

**Speaker Notes:**

> What this slide means: Explains the scientific benchmark protocol built in Phases 3 and 4.
> What to say: To avoid overfitting to 3 hand-crafted files, we generated 30 distinct synthetic topologies—10 Campus, 10 Enterprise, and 10 Data-Center—and ran 5 seeds per algorithm for 450 total runs. Crucially, in Phase 4 we fixed a statistical pitfall: 150 runs are clustered across 30 topologies, so all paired tests and 10,000-resample bootstrap CIs operate at the topology-cluster level.
> Key technical points: Exact checkpoints at 10, 20, 40, 60, 80, and 100 unique evaluations guarantee apples-to-apples budget fairness.
> Likely Q&A: Q: Why is treating 150 runs as independent wrong? A: Five seeds on the same graph share topology structure, inflating effective sample size 5x and understating variance.


---

## Slide 17: Algorithm Comparison Results

- Greedy 0.7802 (99.33%), GA 0.7522 (98.00%), Random 0.5348 (76.67%)
- Chart from phase4_cluster_summary.csv

**Repository Sources:** `experiments/phase4_cluster_summary.csv`, `docs/VALIDATION_REPORT.md`

**Speaker Notes:**

> What this slide means: Presents the verified Phase 4 topology-cluster mean fitness and feasibility rates.
> What to say: Across all 30 topologies at 100 evaluations, Greedy achieved an overall cluster mean of 0.7802 with 99.33% feasibility, Genetic Algorithm achieved 0.7522 with 98.00% feasibility, and Random Search dropped to 0.5348 with 76.67% feasibility—collapsing to just 36% feasibility on complex Data-Center topologies.
> Key technical points: Error bars show 95% cluster bootstrap confidence intervals. We do NOT claim Greedy is universally superior—it excels here because its domain-guided 1-step neighborhood matches a tight 100-evaluation budget.
> Likely Q&A: Q: Why did GA score slightly lower than Greedy at 100 evaluations? A: GA spends part of its 100 evaluations maintaining population diversity and exploring crossover, whereas Greedy exploits AP/bridge bypasses greedily from evaluation 1.


---

## Slide 18: Statistical Validation

- Checkpoint convergence 10..100 & paired forest plot
- Holm-Bonferroni p-values & effect sizes

**Repository Sources:** `experiments/phase3_checkpoint_summary.csv`, `experiments/phase4_topology_paired_stats.csv`

**Speaker Notes:**

> What this slide means: Shows both the anytime convergence curve across evaluation checkpoints and the paired topology-level statistical test results.
> What to say: Looking at the convergence plot, both Greedy and GA rapidly discover feasible high-fitness solutions while Random Search stalls—especially on Data-Center graphs. In paired Wilcoxon tests across the 30 independent topologies with Holm-Bonferroni correction, Greedy outperformed GA on 27 of 30 topologies (p_holm = 1.42e-5), while GA won 3 topologies and both defeated Random Search 30 out of 30 times.
> Key technical points: All conclusions are scoped strictly to 100-evaluation budgets on 8–20 node synthetic graphs.
> Likely Q&A: Q: When might GA beat Greedy? A: On larger multi-modal search spaces with higher evaluation budgets (500–2000+ evaluations) where Greedy gets trapped in 1-step local optima.


---

## Slide 19: Scalability & Adversarial Validation

- Scaling 24..300 nodes up to 23.676s / 9.98 MB
- Adversarial checks from CSV

**Repository Sources:** `experiments/phase3_scalability_results.csv`, `experiments/adversarial_fitness_results.csv`

**Speaker Notes:**

> What this slide means: Demonstrates empirical scaling up to 300 nodes and confirms the fitness function cannot be gamed.
> What to say: We benchmarked progressively larger graphs up to 300 nodes and 600 edges. After removing heavy all-pairs max-flow checks from the inner evaluation loop, a 33-evaluation GA run at 300 nodes finishes in 23.7 seconds with under 10 MB traced memory per evaluation. Adversarially, breaking bridges, disconnecting components, or exceeding budget all get rejected as infeasible.
> Key technical points: Note that API validation caps interactive endpoints at 200 nodes by default (config.py) to keep web requests responsive.
> Likely Q&A: Q: What is the main runtime bottleneck at 300 nodes? A: Running 1 + 8 failure flow simulations per candidate evaluation (3.6 seconds per evaluation at N=300).


---

## Slide 20: Limitations, Future Work, Conclusion & References

- Honest limitations & future scope
- Verified release counts & repository references

**Repository Sources:** `README.md`, `docs/TECHNICAL_REPORT.md`, `docs/VALIDATION_REPORT.md`

**Speaker Notes:**

> What this slide means: Closes with transparent limitations, future roadmap, release test verification, and verified references.
> What to say: To conclude, NEE demonstrates that automated topology evolution can systematically remove single points of failure and relieve congestion within budget constraints. We explicitly recognize our limitations—this is a deterministic graph-flow model on synthetic datasets rather than packet-level emulation or a production rollout. All 18 backend tests, frontend tests, Chrome checks, and statistical integrity scripts pass. Thank you, and I welcome your questions.
> Key technical points: Mention that nsga2_pareto_ranks() is already implemented as an extension point for future Pareto front exploration.
> Likely Q&A: Q: How can I reproduce your benchmark numbers? A: Run scripts/reproduce_experiment.py for any single run or scripts/phase4_statistical_and_integrity.py to verify all 450 runs and cluster statistics.
