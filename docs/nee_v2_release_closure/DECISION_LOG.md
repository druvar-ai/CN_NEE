# Decision Log — Release Closure

- 2026-12-30: Preserve original `AgentPlanner` split policy as baseline (`split_v1`). Add optional versioned candidate policy (`budget_aware_v2`) that avoids splitting tight budgets (`<= 120` evals) into tiny 3-attempt fragments (~32 evals each).
- 2026-12-30: Preserve all historical experiment files under `experiments/` byte-for-byte; write new 900-run evaluation to `experiments/nee_v2_release_closure/`.
- 2026-12-30: Recalculate weighted completion scorecard programmatically and assert sum(weights) == 100%, weighted == weight * score, overall == sum(weighted).
