# NEE 2.0 — Phase 7 Final Scientific Benchmark Report

- **Directory**: `experiments/nee_v2_final/`
- **Matrix**: `30` held-out topologies (`10` campus, `10` enterprise, `10` data-center) × `5` seeds (`301..305`) × `5` configs = **`750` runs** (`all_runs_accounted: true`).
- **Budget**: Identical **`100` `FitnessEngine.evaluate` calls** per run across all 5 configs.
- **Frozen Isolated History Corpus**: `24` runs on `6` bandwidth-scaled distinct topologies (`overlap_with_heldout: false`).
- **Historical Preservation**: All 6 Phase 3–4 CSV SHA-256 hashes verified **100% unchanged**.

## Overall Cluster Summary ($N = 30$ Topologies, 10,000-resample Bootstrap 95% CI)

| Config | Mean Fitness | Median | Std | 95% Boot CI | Feasibility | Mean Runtime |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`greedy`** | **`0.7833`** | **`0.7834`** | `0.0475` | `[0.7662, 0.7998]` | **`100.0%`** | `1.0493s` |
| `genetic_algorithm` | `0.7657` | `0.7805` | `0.0708` | `[0.7386, 0.7882]` | `98.0%` | `1.1160s` |
| `agent_with_history` | `0.6964` | `0.7662` | `0.1905` | `[0.6232, 0.7590]` | `87.3%` | `1.3046s` |
| `agent_no_history` | `0.6956` | `0.7662` | `0.1900` | `[0.6228, 0.7578]` | `87.3%` | `1.3070s` |
| `random_search` | `0.5407` | `0.6416` | `0.2176` | `[0.4606, 0.6140]` | `76.0%` | `1.0070s` |

## Category Summary
- **Campus** (`100%` feasible across all 5): `greedy 0.8163`, `GA 0.8071`, `agent_with_history 0.8056`, `agent_no_history 0.8033`, `random 0.6977`.
- **Enterprise**: `greedy 0.7991` (`100%`), `GA 0.7922` (`100%`), `agent_with_history 0.7741` (`100%`), `agent_no_history 0.7741` (`100%`), `random 0.6067` (`96%`).
- **Data-Center**: `greedy 0.7345` (`100%`), `GA 0.6978` (`94%`), `agent_with_history/no_history 0.5095` (`62%`), `random 0.3177` (`32%`).

## Historical Intelligence Ablation (`N = 150` Paired Runs)
- Retrieved eligible historical cases on **`120 / 150` (`80.0%`)** unseen runs.
- Changed opening strategy on **`10 / 150`** runs (all Campus).
- Mean fitness delta (`with_history - no_history`): **`+0.0008`** (median `0.0000`); Campus `+0.0023`.

## Honest Scientific Conclusions
1. Under a tight `100`-call budget on `8–20` node topologies, single-shot **`greedy`** achieved the highest mean fitness (`0.7833`) and `100%` feasibility, closely followed by corrected **`genetic_algorithm`** (`0.7657`, `98%` feasibility — noticeably closer than pre-Phase-2's `0.7522`).
2. Splitting a tight `100`-call budget across 3 agent attempts (~32 calls each) hurt feasibility on hard **Data-Center** fabrics (`62%` vs `100%` single-shot `greedy`). Future work should allocate larger initial attempts (e.g., `1` attempt under `<= 100` calls).
3. Offline case-based learning (`paired_cases_v1`) activated cleanly on `80%` of unseen runs without leakage and gave a modest `+0.0023` gain on Campus (`+0.0008` overall) — demonstrating functional feedback without overclaiming universal superiority.
