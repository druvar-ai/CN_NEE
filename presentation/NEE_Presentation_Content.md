# Network Evolution Engine (NEE) — College Project Presentation Content

**Presentation File:** `presentation/NEE_College_Project_Presentation.pptx`  
**Total Slides:** 9  
**Target Duration:** 5–7 Minutes  

---

## Slide 1 — Introduction — What is our project?
- **Project Definition:** Network Evolution Engine (NEE) is an automated topology optimization platform that evolves network links and capacities to improve latency, fault resilience, and cost efficiency.
- **Full Name:** Network Evolution Engine (NEE) — full-stack Computer Networks engineering tool.
- **What NEE Does:** Accepts an existing topology, detects weak spots, simulates traffic & failures, and recommends stronger link/capacity designs.
- **Purpose:** Moves beyond manual trial-and-error to balance performance, reliability, and infrastructure cost systematically.
- **Four Integrated Pillars:** Graph Theory (`NetworkX`), Structural Analysis, Deterministic Flow & Failure Simulation, and Optimization Algorithms.
- **Visuals:** Custom Router/Switch/Gateway/Server network diagram + `docs/screenshots/overview.png`.

**Speaker Notes:** Introduce NEE, define topology optimization in plain terms, explain the four integrated pillars, and point to the live Overview dashboard.

---

## Slide 2 — Problem Statement — What problem are we solving?
- **Challenges in Traditional Topology Design:**
  - Network bottlenecks (saturated core/uplink edges raising queuing delay).
  - Single points of failure (articulation nodes and bridge links).
  - Poor resilience (traffic loss during single-link outages).
  - Inefficient bandwidth utilization (overloaded links beside underused links).
  - High infrastructure cost from blind over-provisioning.
  - Difficulty balancing performance, reliability, and cost simultaneously.
- **Why Manual Design Is Hard:** Latency, failure impact, and capital cost interact nonlinearly, and evaluating all combinations of links and capacities manually does not scale.
- **Visuals:** Vulnerable SPOF/bridge/bottleneck illustration + `docs/screenshots/analysis.png`.

**Speaker Notes:** Explain articulation points and bridge links simply, and show how the live Network Analysis view highlights SPOFs (amber) and bridges (red).

---

## Slide 3 — Proposed System — What solution are we suggesting?
- **9-Step Workflow Diagram:** Input Topology → Graph Model → Graph Analysis → Traffic Model → Failure Sim → Candidate Gen → Fitness Eval → Algorithm Comparison → Explainable Recommendations.
- **How NEE Solves It:** Converts topologies into `NetworkX` graphs, analyzes structure, models priority traffic demands, simulates failures, generates and evaluates candidates, compares algorithms, and explains changes with metric deltas.
- **Critical Distinction:** NEE optimizes the **network topology** (links and capacities). **It does NOT replace RIP or OSPF**—routing protocols compute forwarding paths over a fixed graph, while NEE strengthens the graph itself.

**Speaker Notes:** Walk through the 9 steps and emphasize the distinction between topology optimization and packet routing protocols.

---

## Slide 4 — Objective — What do we want to achieve?
- **Five Normalized Objectives (`[0, 1]` with verified default weights):**
  1. Performance (`0.25`) — delivery ratio + latency efficiency.
  2. Resilience (`0.25`) — mean/worst-case delivery & connectivity under failures.
  3. Reliability (`0.20`) — fewer articulation points & bridges + link reliability.
  4. Bandwidth Efficiency (`0.15`) — bottleneck headroom & load balance.
  5. Cost Efficiency (`0.15`) — capital cost relative to budget ceiling.
- **Separate Hard Feasibility Constraints:** Valid graph structure, minimum link bandwidth, connectivity, budget ceiling, and minimum delivery ratio (infeasible candidates are strictly penalized).
- **Expected Goal:** Find stronger topology designs that respect connectivity, budget, and traffic-delivery requirements.
- **Visual:** Bar chart of the 5 repository weights (`backend/app/schemas/optimization.py`).

**Speaker Notes:** Explain normalized `[0, 1]` scoring and why hard constraints act as a strict feasibility gate before soft objective ranking.

---

## Slide 5 — System Architecture — How is the system structured?
- **Frontend (`React` · `TypeScript` · `Vite`):** 9 lazy-loaded views, `React Flow` canvas, `Recharts` charts.
- **REST API (`FastAPI` · `Pydantic`):** `topology_routes`, `analysis_routes`, `simulation_routes`, `optimization_routes` (async background threads), `experiment_routes`.
- **Backend Services (`Python` · `NetworkX` · `NumPy`):** `Topology Manager`, `Network Analyzer`, `Traffic Engine` (`SimulationEngine`), `Failure Engine`, `Fitness Engine`, `Evolution Engine`, `Recommendation Engine`.
- **Storage (`SQLite` · `SQLAlchemy`):** Persistent tables (`topologies`, `nodes`, `links`, `traffic_demands`, `failure_scenarios`, `optimization_jobs`, `optimization_results`, `experiments`) in WAL mode.

**Speaker Notes:** Trace a user request from React UI over HTTP/REST JSON to FastAPI, domain engines, and SQLite persistence.

---

## Slide 6 — Methodology — How are we implementing it?
- **9-Step Execution Pipeline:** Input topology → Build `NetworkX` graph → Analyze structure → Simulate traffic → Inject failures → Evaluate fitness → Run optimization → Compare candidates → Generate recommendations & save experiments.
- **Three Optimization Algorithms:**
  - **Genetic Algorithm:** Tournament selection (`k=3`), connectivity-repaired edge-set crossover, 6 topology mutations, elitism.
  - **Greedy Optimization:** Repeatedly picks the best improving local neighbor (redundancy near SPOFs/bridges, top-utilized upgrades, low-utilized pruning).
  - **Random Search:** Explores 1–3 random valid mutations per candidate under identical budget & constraints.
- **Visual:** Optimization pipeline diagram + `docs/screenshots/evolution.png`.

**Speaker Notes:** Explain signature caching, GA operators (selection, crossover, mutation, elitism), and how Greedy and Random Search serve as structured and random baselines.

---

## Slide 7 — Technologies and Protocols — What tools and communication rules are we using?
- **Technologies (Verified Stack):** `Python`, `FastAPI`, `NetworkX`, `NumPy`, `Pandas`, `React`, `TypeScript`, `Vite`, `React Flow`, `Recharts`, `SQLite`, `SQLAlchemy`.
- **Protocols & Networking Concepts:**
  - `HTTP/REST` JSON API communication between frontend and backend.
  - Graph-based representation of routers, switches, and links (`bandwidth`, `latency`, `cost`, `reliability`).
  - `shortest_latency`, `ecmp`, and `capacity_aware` traffic path-selection strategies.
- **Distinction:**
  - **RIP:** Distance-vector routing protocol using hop count.
  - **OSPF:** Link-state routing protocol using Dijkstra's shortest-path calculation.
  - **NEE:** Network topology optimization framework, not a routing protocol (and does not implement RIP, OSPF, TCP, or UDP).

**Speaker Notes:** Clarify exact software stack and clearly distinguish graph path-selection strategies from real-world routing protocols like RIP and OSPF.

---

## Slide 8 — Expected Outcomes — What results do we expect?
- **Verified Phase 4 Outcomes (100-Evaluation Budget, 30 Topologies, 450 Runs, 2,700 Checkpoints):**
  - **Mean Fitness (Cluster Mean):** Greedy `0.7802` · Genetic Algorithm `0.7522` · Random Search `0.5348`
  - **Feasibility Rate:** Greedy `99.33%` · Genetic Algorithm `98.00%` · Random Search `76.67%`
  - **Statistical Validation:** Topology-level clustering (`N=30`) with `10,000`-resample bootstrap 95% confidence intervals.
  - **Scalability:** Benchmarked from `24` up to `300` nodes (`600` edges; 33-eval GA run in `23.676s`).
- **Scope & Limitation Notes:**
  - Greedy performed best under the tested `100`-evaluation budget and synthetic benchmark conditions (not a claim of universal superiority).
  - Current traffic simulation is a deterministic graph-flow model, not packet-level emulation.
- **Visuals:** Phase 4 comparison bar chart (Mean Fitness with 95% CI & Feasibility Rate) + `docs/screenshots/comparison.png`.

**Speaker Notes:** Present verified results honestly, explain topology-level clustering simply, and state both the benchmark scope and simulation limitation transparently.

---

## Slide 9 — Thank You
- **Network Evolution Engine (NEE)**
- Concluding statement: *Automated, explainable network topology optimization integrating graph analysis, capacity-aware flow simulation, failure testing, and evolutionary search.*
- **Questions & Answers**

**Speaker Notes:** Thank the evaluation panel and invite questions on design, routing boundaries, or benchmark results.
