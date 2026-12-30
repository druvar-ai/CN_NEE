# NEE 2.0 — Release Closure Report

- **Academic Release Status**: **`PASSED`**
- **Authenticated Deployment Status**: **`PARTIAL`** (pending Docker daemon runtime test, hosted CI check, and pre-public upgrades of pinned `starlette` / `python-dotenv`).
- **Commit Audited**: `5eabeb22a17995998a5d1db4bc8f77aaa717008c` (`5eabeb2 final V-3`)
- **Corrected Weighted Completion**: **`93.78%`** | **Remaining**: **`6.22%`** *(assert-verified programmatically; fixed prior 95.1% vs 94.31% discrepancy).*

## Defects Fixed
1. **SQLite WAL backup safety** (`backend/app/services/migrations.py`): Replaced `shutil.copy2` with SQLite online `sqlite3.Connection.backup()`.
2. **Completion scorecard arithmetic**: Programmatically verified `sum(weights) == 100.0`, `weighted == weight * score`.
3. **Acceptance matrix**: Restored full **43-criterion** matrix (`NEE_FINAL_ACCEPTANCE_MATRIX.csv`).
4. **Budget-aware policy candidate** (`backend/app/services/agent/planner.py`): Added `budget_aware_allocations()` (`budget_aware_v2`), improving fresh 30-topology feasibility from `75.56% → 81.11%` overall and `33.33% → 46.67%` on Data-Center fabrics.
