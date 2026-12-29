# NEE 2.0 Phase 2 — Benchmark & Integrity Report

## 1. Historical Artifact Preservation

All 16 historical benchmark files in `experiments/` were verified byte-for-byte unchanged via SHA-256 against the pre-Phase-2 baseline. Zero historical CSV or JSON files were modified or overwritten.

## 2. Impact of Mutation-Weight Bug Fix

Fixing `rng.shuffle(ops)` in `TopologyMutator.mutate_random` restored the intended operator probabilities (`add_link: 0.22`, `add_redundancy: 0.25`, `increase_capacity: 0.22`, `decrease_capacity: 0.11`, `rewire_link: 0.12`, `remove_link: 0.08`).
- **`greedy`** (does not call `mutate_random`): Replays historical `enterprise_05/greedy/203` bit-for-bit (`exact_match: True`).
- **`genetic_algorithm` & `random_search`**: Deterministic under fixed seeds with corrected weights, but differ numerically from historical pre-fix runs (e.g., `campus_01/genetic_algorithm/201` at 100 evals: `0.7950` corrected vs `0.7999` historical).

## 3. Phase 2 Stabilization Smoke Benchmark (`experiments/nee_v2_phase2/`)

- **Artifacts**: `phase2_smoke_benchmark.csv`, `phase2_smoke_manifest.json`
- **Scope**: 3 representative topologies (`campus_01`, `enterprise_05`, `datacenter_02`) × 3 methods × 2 seeds (`201`, `202`) = **18 runs** at `60`-evaluation budget.

| Topology | Method | Seed | Initial | Final | Feasible | Evals | Cache Hits |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `campus_01` | `genetic_algorithm` | 201 | 0.1099 | 0.7659 | True | 60 | 4 |
| `campus_01` | `genetic_algorithm` | 202 | 0.1099 | 0.7362 | True | 60 | 2 |
| `campus_01` | `greedy` | 201 | 0.1099 | 0.7821 | True | 60 | 0 |
| `campus_01` | `greedy` | 202 | 0.1099 | 0.7900 | True | 60 | 3 |
| `campus_01` | `random_search` | 201 | 0.1099 | 0.6529 | True | 60 | 6 |
| `campus_01` | `random_search` | 202 | 0.1099 | 0.6778 | True | 60 | 3 |
| `enterprise_05` | `genetic_algorithm` | 201 | 0.1162 | 0.8110 | True | 60 | 2 |
| `enterprise_05` | `genetic_algorithm` | 202 | 0.1162 | 0.7739 | True | 60 | 5 |
| `enterprise_05` | `greedy` | 201 | 0.1162 | 0.7447 | True | 60 | 0 |
| `enterprise_05` | `greedy` | 202 | 0.1162 | 0.8370 | True | 60 | 0 |
| `enterprise_05` | `random_search` | 201 | 0.1162 | 0.6237 | True | 60 | 1 |
| `enterprise_05` | `random_search` | 202 | 0.1162 | 0.7416 | True | 60 | 1 |
| `datacenter_02` | `genetic_algorithm` | 201 | 0.1095 | 0.6873 | True | 60 | 2 |
| `datacenter_02` | `genetic_algorithm` | 202 | 0.1095 | 0.6578 | True | 60 | 1 |
| `datacenter_02` | `greedy` | 201 | 0.1095 | 0.6801 | True | 60 | 1 |
| `datacenter_02` | `greedy` | 202 | 0.1095 | 0.6389 | True | 60 | 0 |
| `datacenter_02` | `random_search` | 201 | 0.1095 | 0.1548 | False | 60 | 2 |
| `datacenter_02` | `random_search` | 202 | 0.1095 | 0.1472 | False | 60 | 0 |

## 4. Scientific Limitations

This 18-run run is strictly a **stabilization smoke benchmark** verifying corrected execution, feasibility, evaluation-budget caps, and caching. Do **not** draw statistical superiority claims from this sample; a full 30-topology Phase 3/4 re-run would be needed if publishing updated GA/Random numbers under corrected weights.
