# Network Evolution Engine — Scientific Validation & Browser Verification Report

## Part I — Real Google Chrome Browser Validation (Phase 2)

Executed via [scripts/browser_validation.py](../scripts/browser_validation.py) against live FastAPI (`127.0.0.1:8001`) + Vite dev server (`127.0.0.1:5173`) driving `C:\Program Files\Google\Chrome\Application\chrome.exe` via Playwright:

- **Console errors**: `0` | **Uncaught page errors**: `0` | **HTTP 5xx responses**: `0`
- **Responsive viewport (`768×900`)**: `scrollWidth = 768`, `clientWidth = 768` (zero horizontal overflow)

### Verified Flows Across All 9 Pages
1. **Overview**: Backend status `Connected`, Small Campus Network metrics matched live `/api/analysis/{id}` and `/api/simulation/{id}` (`184.18 ms`, `100.0%` max utilization, `2` articulation points).
2. **Topology Designer**: Created `"Chrome Audit Net"`, added node `SW2` and link `R1–SW2`, dragged `SW2` across the React Flow canvas with mouse events and verified coordinate displacement, edited `SW2` and `L1`, verified `400` duplicate-node validation alert, and deleted `SW2`.
3. **Network Analysis**: Re-ran graph analysis and verified centrality and alternative-path tables.
4. **Traffic Simulation**: Switched to `ecmp`, ran simulation, verified Recharts utilization SVG and flow delivery table.
5. **Failure Laboratory**: Applied saved preset `"Core Router R2 Failure"`, ran failure suite, and clicked scenario rows to inspect failed topology state.
6. **Evolution Engine**: Tested live cancellation (`Cancel Job`), completed a `10×5` GA run, verified fitness chart, explainable recommendations, and experiment persistence.
7. **Optimization Comparison**: Verified Before/After side-by-side graphs and executed live 3-method benchmark.
8. **Experiment History**: Verified persisted experiment survived a full browser reload (`page.reload()`).
9. **Settings**: Verified runtime diagnostics (`deterministic_graph_flow_model`, `optional_wsl2_only`).

---

## Part II — Generalized Checkpointed Benchmark & Clustered Statistical Inference (Phases 3–4)

### 1. Evaluation Definition & Experimental Integrity
- **Definition of 1 Fitness Evaluation**: One invocation of `FitnessEngine.evaluate` on a unique, structurally valid candidate topology (including baseline #1). Memoized signature cache hits are tracked separately (`cache_hits`) and do not consume evaluation budget; invalid/rejected mutations (`None`) are never counted.
- **Experimental Design**: **30 distinct synthetic topologies** ([scripts/topology_generators.py](../scripts/topology_generators.py)) — 10 Campus (`8–15` nodes), 10 Enterprise (`10–18` nodes), 10 Data-Center (`12–20` nodes) — × **5 seeds** (`201..205`) × **3 algorithms** = **450 runs** with exact checkpoints at `[10, 20, 40, 60, 80, 100]` evaluations ([scripts/phase3_benchmark.py](../scripts/phase3_benchmark.py)).
- **Shared Configuration**: `evaluation_budget = 100`, `max_failure_scenarios = 12`, `routing_strategy = capacity_aware`, weights `(0.25, 0.25, 0.20, 0.15, 0.15)`, hard constraints (`budget_multiplier = 1.6`, `min_link_bandwidth_mbps = 100`, `min_delivery_ratio = 0.90`, `require_full_connectivity = True`).
- **Reproducibility & Integrity Manifest**: [experiments/phase4_experiment_manifest.json](../experiments/phase4_experiment_manifest.json) records seeds, parameters, package versions, Git revision, UTC timestamp, and SHA-256 hashes of all raw CSVs. All 450 runs and 2,700 checkpoint rows passed automated integrity checks ([scripts/phase4_statistical_and_integrity.py](../scripts/phase4_statistical_and_integrity.py)).

### 2. Run-Level Descriptive Statistics vs. Topology-Level Clustered Inference
Because the 5 random seeds evaluated on the same topology share network structure, treating all 150 runs as independent observations causes pseudoreplication. Therefore:
- **Run-level statistics** (`N = 50` runs/category, `N = 150` overall) describe dispersion across individual runs (`experiments/phase3_summary_by_category.csv`).
- **Statistical inference** is performed strictly at the **topology-cluster level** (`N = 10` independent topologies/category, `N = 30` overall), by averaging across the 5 seeds per topology ([experiments/phase4_topology_level_aggregates.csv](../experiments/phase4_topology_level_aggregates.csv)) and computing **10,000-resample cluster bootstrap 95% CIs** (`experiments/phase4_cluster_summary.csv`) and **topology-level paired Wilcoxon signed-rank tests with Holm-Bonferroni correction** (`experiments/phase4_topology_paired_stats.csv`).

### 3. Topology-Level Cluster Summary (100-Evaluation Budget)

| Category | Method | Topologies ($N$) | Runs | Cluster Mean | Cluster Median | Cluster Std | Student-$t$ 95% CI | Cluster Bootstrap 95% CI | Feasibility Rate |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Campus** | `greedy` | 10 | 50 | **0.8113** | **0.8141** | 0.0227 | [0.7951, 0.8275] | [0.7972, 0.8245] | **100.0%** |
| **Campus** | `genetic_algorithm` | 10 | 50 | 0.7959 | 0.7942 | 0.0239 | [0.7788, 0.8130] | [0.7819, 0.8108] | **100.0%** |
| **Campus** | `random_search` | 10 | 50 | 0.6871 | 0.6896 | 0.0337 | [0.6630, 0.7112] | [0.6655, 0.7060] | **100.0%** |
| **Enterprise** | `greedy` | 10 | 50 | **0.7983** | **0.7843** | 0.0363 | [0.7723, 0.8242] | [0.7783, 0.8213] | **100.0%** |
| **Enterprise** | `genetic_algorithm` | 10 | 50 | 0.7760 | 0.7720 | 0.0436 | [0.7447, 0.8072] | [0.7504, 0.8030] | **100.0%** |
| **Enterprise** | `random_search` | 10 | 50 | 0.5884 | 0.6115 | 0.0644 | [0.5423, 0.6345] | [0.5493, 0.6246] | 94.0% |
| **Data-Center** | `greedy` | 10 | 50 | **0.7311** | **0.7432** | 0.0562 | [0.6909, 0.7712] | [0.6965, 0.7616] | **98.0%** |
| **Data-Center** | `genetic_algorithm` | 10 | 50 | 0.6849 | 0.7137 | 0.0901 | [0.6204, 0.7494] | [0.6259, 0.7294] | 94.0% |
| **Data-Center** | `random_search` | 10 | 50 | 0.3290 | 0.2083 | 0.2354 | [0.1606, 0.4974] | [0.1989, 0.4719] | 36.0% |
| **Overall** | `greedy` | **30** | 150 | **0.7802** | **0.7830** | 0.0531 | [0.7604, 0.8001] | [0.7609, 0.7977] | **99.33%** |
| **Overall** | `genetic_algorithm` | **30** | 150 | 0.7522 | 0.7625 | 0.0755 | [0.7240, 0.7804] | [0.7235, 0.7764] | 98.00% |
| **Overall** | `random_search` | **30** | 150 | 0.5348 | 0.6316 | 0.2060 | [0.4579, 0.6117] | [0.4586, 0.6033] | 76.67% |

### 4. Topology-Level Paired Inference (Holm-Bonferroni Corrected)

| Category ($N_{\text{topo}}$) | Comparison (`A` vs `B`) | Topo Wins (A / B) | Mean $\Delta$ | Cluster Bootstrap 95% CI | Cohen's $d_z$ | Rank-Biserial $r$ | $p_{\text{wilcoxon, Holm}}$ | Significant ($\alpha=0.05$) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Campus** (10) | `GA` vs `Greedy` | 1 / 9 | -0.0154 | [-0.0260, -0.0065] | -0.922 | -0.818 | `0.0249` | Yes (Greedy higher) |
| **Campus** (10) | `GA` vs `Random` | 10 / 0 | +0.1088 | [+0.0929, +0.1240] | +4.160 | +1.000 | `0.0178` | Yes (GA higher) |
| **Campus** (10) | `Greedy` vs `Random` | 10 / 0 | +0.1242 | [+0.1110, +0.1375] | +5.530 | +1.000 | `0.0178` | Yes (Greedy higher) |
| **Enterprise** (10) | `GA` vs `Greedy` | 1 / 9 | -0.0223 | [-0.0305, -0.0138] | -1.572 | -0.964 | `0.0178` | Yes (Greedy higher) |
| **Enterprise** (10) | `GA` vs `Random` | 10 / 0 | +0.1875 | [+0.1599, +0.2155] | +3.903 | +1.000 | `0.0178` | Yes (GA higher) |
| **Enterprise** (10) | `Greedy` vs `Random` | 10 / 0 | +0.2098 | [+0.1853, +0.2360] | +4.809 | +1.000 | `0.0178` | Yes (Greedy higher) |
| **Data-Center** (10) | `GA` vs `Greedy` | 1 / 9 | -0.0462 | [-0.0805, -0.0171] | -0.870 | -0.855 | `0.0191` | Yes (Greedy higher) |
| **Data-Center** (10) | `GA` vs `Random` | 10 / 0 | +0.3559 | [+0.2348, +0.4669] | +1.768 | +1.000 | `0.0178` | Yes (GA higher) |
| **Data-Center** (10) | `Greedy` vs `Random` | 10 / 0 | +0.4021 | [+0.2739, +0.5177] | +1.939 | +1.000 | `0.0178` | Yes (Greedy higher) |
| **Overall** (30) | `GA` vs `Greedy` | 3 / 27 | -0.0280 | [-0.0415, -0.0169] | -0.806 | -0.910 | `1.42e-05` | Yes (Greedy higher) |
| **Overall** (30) | `GA` vs `Random` | 30 / 0 | +0.2174 | [+0.1655, +0.2753] | +1.389 | +1.000 | `5.48e-06` | Yes (GA higher) |
| **Overall** (30) | `Greedy` vs `Random` | 30 / 0 | +0.2454 | [+0.1897, +0.3077] | +1.465 | +1.000 | `5.48e-06` | Yes (Greedy higher) |

### 5. Checkpoint Trajectory (`10, 20, 40, 60, 80, 100` Evaluations, Overall $N=150$ Runs)

| Evaluations | Greedy (Feas. Rate / Mean Feas. Fit) | GA (Feas. Rate / Mean Feas. Fit) | Random Search (Feas. Rate / Mean Feas. Fit) |
| :---: | :---: | :---: | :---: |
| **10** | 50.0% / 0.2998 | 50.0% / **0.3072** | 47.3% / 0.2909 |
| **20** | **68.7%** / **0.4411** | 65.3% / 0.4243 | 58.0% / 0.3622 |
| **40** | **84.0%** / **0.5846** | 80.0% / 0.5563 | 70.0% / 0.4450 |
| **60** | **92.7%** / **0.6816** | 88.0% / 0.6386 | 74.7% / 0.4796 |
| **80** | **96.7%** / **0.7373** | 92.7% / 0.6927 | 74.7% / 0.4839 |
| **100** | **99.3%** / **0.7790** | 98.0% / 0.7487 | 76.7% / 0.5004 |

![Fitness vs Evaluations](figures/fitness_vs_evaluations.svg)

---

## Part III — Extended Scalability Benchmark (`24` to `300` Nodes)

Executed via [scripts/phase3_scalability.py](../scripts/phase3_scalability.py) (`pop_size = 8`, `generations = 5`, `max_failure_scenarios = 8`):

| Nodes | Edges | Demands | Analysis | Single Sim | Single Fitness Eval | GA Runtime (Evals) | Amortized ms/Eval | Single-Eval Peak Mem |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 24 | 48 | 6 | 13.5 ms | 1.0 ms | 63.5 ms | 0.463s (36) | 12.86 ms | 0.88 MB |
| 50 | 100 | 10 | 60.8 ms | 2.4 ms | 148.3 ms | 1.182s (36) | 32.83 ms | 1.72 MB |
| 100 | 200 | 20 | 133.8 ms | 7.4 ms | 451.3 ms | 3.525s (36) | 97.92 ms | 3.39 MB |
| 150 | 300 | 30 | 312.3 ms | 18.0 ms | 1002.4 ms | 8.025s (37) | 216.89 ms | 5.02 MB |
| 200 | 400 | 40 | 498.8 ms | 30.1 ms | 1641.4 ms | 12.851s (36) | 356.97 ms | 6.74 MB |
| 300 | 600 | 60 | 1012.2 ms | 59.9 ms | 3605.7 ms | 23.676s (33) | 717.45 ms | 9.98 MB |

![Runtime vs Network Size](figures/runtime_vs_network_size.svg)

---

## Part IV — Engineering Review & Frontend Bundle Optimization

1. **GA Population Diversity**: Final population diversity ratio (`unique_signatures / pop_size`) remained `1.000` (`12/12` unique individuals) across tested categories.
2. **Mutation Effectiveness (30 trials/op)**: `add_redundancy` (`30/30` valid, `30/30` improved), `add_link` (`30/30` valid, `29/30` improved), `rewire_link` (`30/30` valid, `25/30` improved), `decrease_capacity` (`30/30` valid, `9/30` improved), `increase_capacity` (`30/30` valid, `8/30` improved), `remove_link` (`30/30` valid, `0/30` improved on sparse baselines).
3. **Fitness Normalization Stability (`N = 8..200`)**: Sub-scores remained bounded in `[0, 1]` with `perf=0.775`, `res=1.000`, `rel=0.992`, `cost=0.594` invariant across size.
4. **Frontend Bundle Optimization**: Route-level `React.lazy` + `Suspense` and Vite `manualChunks` reduced entry JS from **838.48 kB** to **11.92 kB** (`4.22 kB` gzip) with zero Vite chunk warnings.
