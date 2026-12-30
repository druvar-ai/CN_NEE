# NEE 2.0 — Database Migration Report

- **Engine**: SQLite via SQLAlchemy 2.0 (`PRAGMA foreign_keys=ON`, `PRAGMA journal_mode=WAL`).
- **Total ORM Tables**: **16** (9 core + `comparison_jobs` + 4 `agent_*` + `users` + `auth_sessions`) plus `schema_versions`.
- **Strategy**: `backend/app/services/migrations.py` (`apply_additive_migration`) performs timestamped file backup, non-destructive `Base.metadata.create_all`, and version tracking (`2.0.0`).
- **Verification**: `test_additive_migration_preserves_existing_db_and_creates_backup` passed inside `65/65` pytest suite.
