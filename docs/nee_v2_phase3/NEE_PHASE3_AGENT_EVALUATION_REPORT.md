# NEE 2.0 Phase 3 — Agent Effectiveness Smoke Evaluation

- **Artifacts**: `experiments/nee_v2_phase3_agent/phase3_agent_smoke_eval.csv` and `phase3_agent_smoke_manifest.json`
- **Shared Parameters**: `evaluation_budget = 60` (identical across all 4 runners), `seed = 201`, `routing_strategy = capacity_aware`, identical constraints & failure suites.

| Topology | Runner | Final Fitness | Feasible | Evals Used | Attempts | Strategies Used |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| `campus_01` | `greedy` | `0.7821` | True | 60 | 1 | `greedy` |
| `campus_01` | `genetic_algorithm` | `0.7659` | True | 60 | 1 | `genetic_algorithm` |
| `campus_01` | `random_search` | `0.6529` | True | 60 | 1 | `random_search` |
| `campus_01` | **`autonomous_agent`** | **`0.7647`** | **True** | **60** | 3 | `greedy -> greedy -> greedy` |
| `enterprise_05` | `greedy` | `0.7447` | True | 60 | 1 | `greedy` |
| `enterprise_05` | `genetic_algorithm` | `0.8110` | True | 60 | 1 | `genetic_algorithm` |
| `enterprise_05` | `random_search` | `0.6237` | True | 60 | 1 | `random_search` |
| `enterprise_05` | **`autonomous_agent`** | **`0.8087`** | **True** | **60** | 3 | `greedy -> greedy -> greedy` |
| `datacenter_02` | `greedy` | `0.6801` | True | 60 | 1 | `greedy` |
| `datacenter_02` | `genetic_algorithm` | `0.6873` | True | 60 | 1 | `genetic_algorithm` |
| `datacenter_02` | `random_search` | `0.1548` | False | 60 | 1 | `random_search` |
| `datacenter_02` | **`autonomous_agent`** | **`0.7085`** | **True** | **60** | 3 | `greedy -> greedy -> greedy` |

## Honest Interpretation
- On `datacenter_02`, the agent **beat all 3 fixed baselines** (`0.7085` vs `0.6873` GA, `0.6801` Greedy, `0.1548` Random).
- On `enterprise_05`, the agent essentially matched GA (`0.8087` vs `0.8110`) and beat Greedy (`+0.0640`).
- On `campus_01`, the agent was slightly below fixed Greedy (`0.7647` vs `0.7821`) because splitting 60 evals across 3 attempts incurred overhead.
- **Note**: Smoke evaluation only; not a statistical proof of superiority.
