# NEE 2.0 — AI Budget Allocation Policy Evaluation (`budget_aware_v2` vs `split_v1`)

- **Dataset**: `experiments/nee_v2_release_closure/` (`30` fresh bandwidth- and latency-shifted topologies × `3` seeds `501..503` × `4` configs = **`360` runs**, zero overlap with historical benchmarks).
- **Budget**: Identical **`100` `FitnessEngine.evaluate` calls** across all configs.
- **Hypothesis Tested**: Does avoiding 3-way fragmentation of tight `100`-call budgets (`[34, 32, 32]` → `[98]`) improve feasibility and fitness?

## Results ($N = 30$ Topologies, 10,000-resample Cluster Bootstrap 95% CI)

| Scope | Configuration | Mean Fitness | 95% Boot CI | Feasibility |
| :--- | :--- | :---: | :---: | :---: |
| **Overall** | `genetic_algorithm` | **`0.7474`** | `[0.7157, 0.7745]` | **`96.67%`** |
| **Overall** | `greedy` | `0.7442` | `[0.7032, 0.7777]` | `95.56%` |
| **Overall** | **`agent_budget_aware_v2`** | **`0.6333`** | `[0.5491, 0.7060]` | **`81.11%`** |
| **Overall** | `agent_split_v1` | `0.6323` | `[0.5340, 0.7198]` | `75.56%` |
| **Data-Center** | `genetic_algorithm` | **`0.6663`** | `[0.6044, 0.7224]` | **`90.00%`** |
| **Data-Center** | `greedy` | `0.6473` | `[0.5580, 0.7153]` | `86.67%` |
| **Data-Center** | **`agent_budget_aware_v2`** | **`0.4145`** | `[0.2582, 0.5750]` | **`46.67%`** |
| **Data-Center** | `agent_split_v1` | `0.3516` | `[0.2122, 0.5259]` | `33.33%` |

## Decision
**Hypothesis partially confirmed.** `budget_aware_v2` improved overall feasibility by **`+5.55%`** (`75.56% → 81.11%`) and Data-Center feasibility by **`+13.34%`** (`33.33% → 46.67%`, mean fitness **`+0.0629`**). However, single-shot `genetic_algorithm` (`96.67%`) and `greedy` (`95.56%`) remained stronger on Data-Center fabrics. Both `split_v1` (preserving Phase 4 compatibility) and `budget_aware_v2` (`AgentPlanner.budget_aware_allocations`) are retained and documented honestly without overclaiming superiority.
