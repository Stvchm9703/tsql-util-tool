"""DB tracking table helpers for the migrate module."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

from tsql_util.migrate.config import MigrateConfig
from tsql_util.migrate.migration import Migration
from tsql_util.migrate.repository import AppliedRow

if TYPE_CHECKING:
    import pyodbc


def _qualified(cfg: MigrateConfig) -> str:
    return f"[{cfg.tracking_schema}].[{cfg.tracking_table}]"


def ensure_table(conn: pyodbc.Connection, cfg: MigrateConfig) -> None:
    """Create the tracking table if it does not already exist."""
    qualified = _qualified(cfg)
    check_sql = (
        "IF NOT EXISTS ("
        "SELECT 1 FROM sys.tables t "
        "JOIN sys.schemas s ON s.schema_id = t.schema_id "
        "WHERE s.name = ? AND t.name = ?"
        ") "
        f"CREATE TABLE {qualified} ("
        "version VARCHAR(32) NOT NULL PRIMARY KEY, "
        "name NVARCHAR(260) NOT NULL, "
        "applied_at VARCHAR(32) NOT NULL, "
        "checksum VARCHAR(64) NOT NULL"
        ");"
    )
    cur = conn.cursor()
    cur.execute(check_sql, cfg.tracking_schema, cfg.tracking_table)
    conn.commit()


def applied_versions(conn: pyodbc.Connection, cfg: MigrateConfig) -> dict[str, AppliedRow]:
    """Return a dict of version -> AppliedRow for all rows in the tracking table."""
    qualified = _qualified(cfg)
    cur = conn.cursor()
    cur.execute(f"SELECT version, name, applied_at, checksum FROM {qualified} ORDER BY version")
    rows = cur.fetchall()
    return {
        row[0]: AppliedRow(
            version=row[0],
            name=row[1],
            applied_at=row[2],
            checksum=row[3],
        )
        for row in rows
    }


def record(conn: pyodbc.Connection, cfg: MigrateConfig, m: Migration) -> None:
    """Insert a row for a freshly applied migration. Does NOT commit."""
    qualified = _qualified(cfg)
    applied_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    cur = conn.cursor()
    cur.execute(
        f"INSERT INTO {qualified} (version, name, applied_at, checksum) VALUES (?, ?, ?, ?)",
        m.version,
        m.name,
        applied_at,
        m.checksum,
    )


def unrecord(conn: pyodbc.Connection, cfg: MigrateConfig, version: str) -> None:
    """Delete the tracking row for a rolled-back migration. Does NOT commit."""
    qualified = _qualified(cfg)
    cur = conn.cursor()
    cur.execute(f"DELETE FROM {qualified} WHERE version = ?", version)
