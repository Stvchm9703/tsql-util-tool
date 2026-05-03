"""Build a `DatabaseMeta` from optional CREATE DATABASE DDL plus runtime defaults."""

from __future__ import annotations

from datetime import UTC, datetime

import sqlglot
from sqlglot import expressions as exp

from tsql_util.parse.sqlglot_facade import parse_statements
from tsql_util.schema import DatabaseMeta, ToolMeta

SCHEMA_VERSION = 1


def build_meta(db_name: str, create_database_sql: str | None) -> DatabaseMeta:
    """Construct DatabaseMeta. CREATE DATABASE name (if parseable) wins over `db_name`."""
    name = db_name
    if create_database_sql:
        try:
            for stmt in parse_statements(create_database_sql):
                if isinstance(stmt, exp.Create) and stmt.kind == "DATABASE":
                    extracted = _extract_db_name(stmt)
                    if extracted:
                        name = extracted
                        break
        except Exception:
            # sqlglot couldn't handle it; fall back to db_name.
            pass

    return DatabaseMeta(
        name=name,
        tool=ToolMeta(
            schema_version=SCHEMA_VERSION,
            backup_time=_now_utc_iso(),
            source="parse",
            sqlglot_version=sqlglot.__version__,
        ),
    )


def _extract_db_name(node: exp.Create) -> str | None:
    target = node.this
    if hasattr(target, "name") and target.name:
        return target.name
    if hasattr(target, "this") and hasattr(target.this, "name"):
        return target.this.name
    return None


def _now_utc_iso() -> str:
    """ISO 8601 UTC timestamp with `Z` suffix (e.g. 2026-05-03T10:00:00Z)."""
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
