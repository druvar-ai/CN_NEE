# NEE 2.0 — AI Capability Audit (Post-Astra)

## Verified AI Maturity Level
**Level 4 — Adaptive autonomous decision-support agent** *(independently verified via `pytest` 54/54 AND real Chrome Playwright E2E across all 10 views).*

## Technique Classification
| AI Technique | Status | Evidence |
| :--- | :--- | :--- |
| Evolutionary computation (GA) | **Implemented & verified** | `evolution_engine.py` |
| Heuristic domain-aware search (Greedy) | **Implemented & verified** | `evolution_engine.py` |
| Rule-based diagnosis & planning | **Implemented & verified** | `diagnosis.py`, `planner.py`, `strategy_selector.py` |
| Adaptive multi-attempt orchestration | **Implemented & verified** | `orchestrator.py`, `adaptive_controller.py` |
| **Offline historical statistical/case-based learning** | **Implemented & verified (Astra Phase 4)** | `backend/app/services/agent/history.py` (`paired_cases_v1`) |
| Trained ML algorithm selector | Absent | No sklearn/PyTorch/model artifacts |
| Large language models (LLM) / NLP | Absent | Zero LLM libs/keys/routes (Phase 5 not started) |
| Reinforcement learning (RL) | Absent | Not implemented |

## Does Historical Learning Actually Change Agent Decisions?
**YES — verified by `test_phase4_history.py` AND live Playwright E2E (`scripts/browser_validation.py`):**
- Opening-method adjustment: requires `>= 2` matched topology/seed pairs and `>= 75%` agreement; adds `0.25 * agreement` (2–3 pairs) or `0.45 * agreement` (`>= 4` pairs) heuristic bonus.
- Retry allocation adjustment: requires `>= 2` automatic multi-attempt runs with default splits; shifts up to `10%` of attempt allowance within the exact same global ceiling.
- Opt-out (`use_history=false`), explicit replay (`history_run_ids`), and manual lock (`auto_select_strategy=false`) all work cleanly.
