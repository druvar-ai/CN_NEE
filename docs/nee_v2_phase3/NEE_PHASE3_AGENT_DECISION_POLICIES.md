# NEE 2.0 Phase 3 — Agent Decision Policies

## 1. Strategy Selection Policy (`strategy_selector.py`)
Explicit heuristic scoring (NOT trained ML; neither algorithm assumed universally superior):
- Base scores: `greedy = 0.50`, `genetic_algorithm = 0.50`.
- Remaining budget `<= 80` evals → `greedy +0.25`; else `ga +0.15`.
- Clear structural targets (`APs > 0` or `bridges > 0` or `overloaded > 0`) → `greedy +0.12`.
- Larger/tightly constrained search space (`nodes >= 16` or infeasible with `cost_ratio >= 0.85`) → `ga +0.20`.
- Higher density (`> 0.25`) with `balanced`/`cost_efficient` goal → `ga +0.10`.
- Adaptive switch bias on `attempt > 1` after stagnation/infeasibility:
  - Previous `greedy` → `ga +0.45`.
  - Previous `genetic_algorithm` → `greedy +0.40`.
- Deterministic cross-process seed derivation: `SHA-256(f"{base_seed}:{attempt_number}:{method}")` (never Python's randomized `hash()`).

## 2. Adaptive Controller Policy (`adaptive_controller.py`)
1. Cancelled → `STOP_CANCELLED`.
2. Target fitness met by feasible candidate → `ACCEPT_RESULT`.
3. Cooperative time limit exceeded → `STOP_TIME_LIMIT`.
4. Max attempts exhausted → `STOP_MAX_ATTEMPTS` (if feasible exists) or `STOP_NO_FEASIBLE`.
5. Remaining attempt budget `< 8` evals → `STOP_BUDGET_EXHAUSTED` or `STOP_NO_FEASIBLE`.
6. Attempt infeasible & no feasible candidate yet → `SWITCH_STRATEGY`.
7. Stagnated or improvement `< 0.005` → `SWITCH_STRATEGY`.
8. Progressing feasible search with budget & attempts left → `RESTART_NEW_SEED`.

**Invariant**: Hard constraints and infrastructure budget are **never** relaxed or increased automatically.
