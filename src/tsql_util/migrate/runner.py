"""Migration runner: apply, rollback, and load-schema operations."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from tsql_util.migrate import tracker
from tsql_util.migrate.config import MigrateConfig
from tsql_util.migrate.migration import Migration
from tsql_util.parse.sqlglot_facade import split_batches

if TYPE_CHECKING:
    import pyodbc


@dataclass
class MigrateStep:
    version: str
    name: str
    direction: str  # "up" | "down"
    status: str  # "applied" | "rolled_back" | "failed"
    error: str = ""


@dataclass
class MigrateResult:
    steps: list[MigrateStep] = field(default_factory=list)

    @property
    def failed(self) -> bool:
        return any(s.status == "failed" for s in self.steps)


def _exec_script(conn: pyodbc.Connection, sql: str) -> None:
    cur = conn.cursor()
    for batch in split_batches(sql):
        cur.execute(batch)


def run_up(
    conn: pyodbc.Connection,
    cfg: MigrateConfig,
    pending: list[Migration],
    *,
    continue_on_error: bool = False,
) -> MigrateResult:
    """Apply pending migrations in order."""
    result = MigrateResult()
    for m in pending:
        try:
            _exec_script(conn, m.up_sql)
            tracker.record(conn, cfg, m)
            conn.commit()
            result.steps.append(
                MigrateStep(version=m.version, name=m.name, direction="up", status="applied")
            )
        except Exception as exc:
            conn.rollback()
            result.steps.append(
                MigrateStep(
                    version=m.version, name=m.name, direction="up", status="failed", error=str(exc)
                )
            )
            if not continue_on_error:
                break
    return result


def run_rollback(
    conn: pyodbc.Connection,
    cfg: MigrateConfig,
    applied_migrations: list[Migration],
    steps: int = 1,
) -> MigrateResult:
    """Roll back the last `steps` applied migrations in reverse order."""
    result = MigrateResult()
    targets = list(reversed(applied_migrations))[:steps]
    for m in targets:
        try:
            _exec_script(conn, m.down_sql)
            tracker.unrecord(conn, cfg, m.version)
            conn.commit()
            result.steps.append(
                MigrateStep(version=m.version, name=m.name, direction="down", status="rolled_back")
            )
        except Exception as exc:
            conn.rollback()
            result.steps.append(
                MigrateStep(
                    version=m.version,
                    name=m.name,
                    direction="down",
                    status="failed",
                    error=str(exc),
                )
            )
            break
    return result


def load_schema(
    conn: pyodbc.Connection,
    cfg: MigrateConfig,
    schema_sql: str,
    baseline: list[Migration],
) -> MigrateResult:
    """Apply a schema SQL dump and baseline the tracking table."""
    result = MigrateResult()
    tracker.ensure_table(conn, cfg)  # commits internally
    try:
        _exec_script(conn, schema_sql)
        existing = tracker.applied_versions(conn, cfg)
        for m in baseline:
            if m.version not in existing:
                tracker.record(conn, cfg, m)
        conn.commit()
        result.steps.append(
            MigrateStep(version="schema", name=cfg.schema_file, direction="up", status="applied")
        )
    except Exception as exc:
        conn.rollback()
        result.steps.append(
            MigrateStep(
                version="schema",
                name=cfg.schema_file,
                direction="up",
                status="failed",
                error=str(exc),
            )
        )
    return result
