# NEE 2.0 — Final Source Changelog (Release Closure Cycle)

- **`backend/app/services/migrations.py`**: Upgraded `backup_sqlite_file()` from `shutil.copy2` to WAL-consistent `sqlite3.Connection.backup()`.
- **`backend/app/services/agent/planner.py`**: Preserved `default_allocations` (`split_v1`) and added versioned candidate `budget_aware_allocations()` (`budget_aware_v2`).
- **`scripts/release_closure_policy_eval.py`**: Added fresh 30-topology held-out comparison runner (`experiments/nee_v2_release_closure/`).
- **`docs/nee_v2_release_closure/`**: Added all 18 closure reports, real NL Chrome E2E screenshots, corrected 43-criterion acceptance matrix, and mathematically verified completion scorecard.
