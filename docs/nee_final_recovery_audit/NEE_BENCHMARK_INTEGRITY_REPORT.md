# NEE 2.0 — Benchmark Integrity Report

## 1. Historical Artifacts (ALL UNCHANGED & SHA-256 VERIFIED)
- `experiments/phase3_topologies_manifest.csv` (30 topologies): **MATCH**
- `experiments/phase3_final_runs.csv` (450 runs): **MATCH**
- `experiments/phase3_checkpoint_runs.csv` (2,700 rows): **MATCH**
- `experiments/phase4_topology_level_aggregates.csv` (90 rows): **MATCH**
- `experiments/phase4_cluster_summary.csv` (12 rows): **MATCH**
- `experiments/phase4_topology_paired_stats.csv` (12 rows): **MATCH**

## 2. NEE 2.0 Phase 2, 3, and 4 Smoke Artifacts
- `experiments/nee_v2_phase2/{phase2_smoke_benchmark.csv,phase2_smoke_manifest.json}`: 18 runs (`campus_01`, `enterprise_05`, `datacenter_02`, 60-eval budget, corrected mutation weights).
- `experiments/nee_v2_phase3_agent/{phase3_agent_smoke_eval.csv,phase3_agent_smoke_manifest.json}`: 12 runs (agent vs fixed Greedy/GA/Random, 60-eval budget, seed 201).
- `experiments/nee_v2_phase4_history/{runs.json,manifest.json}` (**Confirmed Astra Phase 4**): **21 runs**, SHA-256 **MATCH** (`d433d151db95...`), demonstrating offline deterministic case-based learning (method switch & retry allocation shift) on one synthetic campus.

## 3. Scientific Gap Remaining
- No full 30-topology statistical benchmark has yet been re-run under corrected mutation weights (`Phase 2`), exact fitness-call accounting (`Phase 3.5`), or Phase 4 historical learning on **unseen** topologies.
- All historical benchmark CSVs must remain preserved as historical records; any new scientific benchmark should write to a new directory (`experiments/nee_v2_final/`).
