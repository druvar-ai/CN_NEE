"""Safe, non-destructive schema verification & additive migration utility for SQLite."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from sqlalchemy import inspect, text

from app.database import Base


SCHEMA_VERSION = "2.0.0"

EXPECTED_TABLES = {
    "topologies",
    "nodes",
    "links",
    "traffic_demands",
    "failure_scenarios",
    "optimization_jobs",
    "optimization_results",
    "experiments",
    "experiment_metrics",
    "comparison_jobs",
    "agent_runs",
    "agent_steps",
    "agent_attempts",
    "agent_results",
    "users",
    "auth_sessions",
}


def backup_sqlite_file(db_path: Path) -> Path:
    """Create a WAL-consistent timestamped backup copy using SQLite's online backup API."""
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup = db_path.with_suffix(f".backup-{ts}.db")
    src = sqlite3.connect(str(db_path))
    dst = sqlite3.connect(str(backup))
    try:
        src.backup(dst)
        dst.commit()
    finally:
        dst.close()
        src.close()
    return backup


def apply_additive_migration(engine, db_path: Path | None = None) -> dict:
    """Ensure all NEE 2.0 tables exist without dropping or altering existing user records."""
    from app.models import agent, auth, experiment, link, node, topology  # noqa: F401

    backup_created = None
    if db_path is not None and db_path.exists():
        backup_created = str(backup_sqlite_file(db_path))

    before_tables = set(inspect(engine).get_table_names())
    Base.metadata.create_all(bind=engine)
    after_tables = set(inspect(engine).get_table_names())
    added = sorted(after_tables - before_tables)

    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE IF NOT EXISTS schema_versions ("
                "version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)"
            )
        )
        conn.execute(
            text("INSERT OR IGNORE INTO schema_versions (version, applied_at) VALUES (:v, :t)"),
            {"v": SCHEMA_VERSION, "t": datetime.now(timezone.utc).isoformat()},
        )

    missing = sorted(EXPECTED_TABLES - after_tables)
    return {
        "schema_version": SCHEMA_VERSION,
        "backup_created": backup_created,
        "tables_before": len(before_tables),
        "tables_after": len(after_tables),
        "tables_added": added,
        "missing_expected_tables": missing,
        "ok": len(missing) == 0,
    }
