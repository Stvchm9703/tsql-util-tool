"""Recreate database objects and reload CSV data from a description set."""

from __future__ import annotations

import csv
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from tsql_util.backup.data_dumper import NULL_SENTINEL
from tsql_util.diff.loader import DescriptionSet, load_description_set
from tsql_util.parse.dependency import build_dependency_graph, topological_order

if TYPE_CHECKING:
    import pyodbc

log = logging.getLogger(__name__)


@dataclass
class RestoreResult:
    created: list[str]
    failed: list[tuple[str, str]]  # (qualified_name, error_message)
    rows_loaded: dict[str, int]    # qualified_name → row count


def restore_from_directory(
    desc_dir: Path,
    conn: "pyodbc.Connection",
    *,
    strict: bool = False,
) -> RestoreResult:
    """Recreate all objects from description files, then reload CSV data."""
    ds = load_description_set(desc_dir)
    return restore_from_set(ds, desc_dir, conn, strict=strict)


def restore_from_set(
    ds: DescriptionSet,
    desc_dir: Path,
    conn: "pyodbc.Connection",
    *,
    strict: bool = False,
) -> RestoreResult:
    created: list[str] = []
    failed: list[tuple[str, str]] = []
    rows_loaded: dict[str, int] = {}

    all_objects: list[Any] = (
        list(ds.tables.values())
        + list(ds.views.values())
        + list(ds.procedures.values())
        + list(ds.functions.values())
        + list(ds.synonyms.values())
        + list(ds.types.values())
    )

    # Build dep graph and execute in topological order
    g = build_dependency_graph(all_objects)
    try:
        ordered_names = topological_order(g)
    except Exception:
        ordered_names = [obj.qualified_name for obj in all_objects]

    obj_map = {obj.qualified_name: obj for obj in all_objects}

    for qn in ordered_names:
        obj = obj_map.get(qn)
        if obj is None:
            continue
        ddl = _object_ddl(obj)
        if not ddl:
            continue
        cur = conn.cursor()
        try:
            cur.execute(ddl)
            conn.commit()
            created.append(qn)
        except Exception as exc:
            conn.rollback()
            failed.append((qn, str(exc)))
            log.warning("Failed to create %s: %s", qn, exc)
            if strict:
                raise

    # Reload CSV data for tables
    data_dir = desc_dir / "data"
    for qn, tbl in ds.tables.items():
        csv_path = data_dir / f"{tbl.schema}.{tbl.name}.csv"
        if not csv_path.exists():
            continue
        count = _load_csv(conn, tbl.schema, tbl.name, csv_path, strict=strict)
        rows_loaded[qn] = count

    return RestoreResult(created=created, failed=failed, rows_loaded=rows_loaded)


def _object_ddl(obj: Any) -> str | None:
    from tsql_util.schema import (
        FunctionDescription,
        ProcedureDescription,
        SynonymDescription,
        TableDescription,
        ViewDescription,
        AliasTypeDescription,
        TableTypeDescription,
    )

    if isinstance(obj, (ViewDescription, ProcedureDescription, FunctionDescription)):
        return obj.body
    if isinstance(obj, SynonymDescription):
        return (
            f"CREATE SYNONYM [{obj.schema}].[{obj.name}]"
            f" FOR [{obj.target_schema}].[{obj.target_name}];"
        )
    if isinstance(obj, AliasTypeDescription):
        null_str = "NULL" if obj.nullable else "NOT NULL"
        return f"CREATE TYPE [{obj.schema}].[{obj.name}] FROM {obj.base_type} {null_str};"
    if isinstance(obj, TableDescription):
        return _table_ddl(obj)
    return None


def _table_ddl(t: Any) -> str:
    from tsql_util.schema import ConstraintType

    parts: list[str] = []
    for col in t.columns:
        tokens = [f"[{col.name}]", col.data_type]
        if col.identity:
            tokens.append(f"IDENTITY({col.identity.seed},{col.identity.increment})")
        tokens.append("NULL" if col.nullable else "NOT NULL")
        if col.default:
            tokens.append(f"DEFAULT {col.default}")
        if col.check:
            tokens.append(f"CHECK ({col.check})")
        parts.append("  " + " ".join(tokens))

    for con in t.constraints:
        if con.type == ConstraintType.PRIMARY_KEY:
            clustered = " CLUSTERED" if con.clustered else " NONCLUSTERED"
            cols = ", ".join(f"[{c}]" for c in con.columns)
            parts.append(f"  CONSTRAINT [{con.name}] PRIMARY KEY{clustered} ({cols})")
        elif con.type == ConstraintType.UNIQUE:
            cols = ", ".join(f"[{c}]" for c in con.columns)
            parts.append(f"  CONSTRAINT [{con.name}] UNIQUE ({cols})")
        elif con.type == ConstraintType.FOREIGN_KEY:
            fk = con.fk
            cols = ", ".join(f"[{c}]" for c in con.columns)
            ref_cols = ", ".join(f"[{c}]" for c in fk.ref_columns)
            parts.append(
                f"  CONSTRAINT [{con.name}] FOREIGN KEY ({cols})"
                f" REFERENCES [{fk.ref_schema}].[{fk.ref_table}] ({ref_cols})"
                f" ON DELETE {fk.on_delete} ON UPDATE {fk.on_update}"
            )
        elif con.type == ConstraintType.CHECK and con.expression:
            parts.append(f"  CONSTRAINT [{con.name}] CHECK ({con.expression})")

    body = ",\n".join(parts)
    return f"CREATE TABLE [{t.schema}].[{t.name}] (\n{body}\n);"


def _load_csv(
    conn: "pyodbc.Connection",
    schema: str,
    name: str,
    csv_path: Path,
    *,
    strict: bool,
) -> int:
    cur = conn.cursor()
    qname = f"[{schema}].[{name}]"
    rows_loaded = 0

    with csv_path.open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        cols = reader.fieldnames or []
        placeholders = ", ".join("?" for _ in cols)
        col_list = ", ".join(f"[{c}]" for c in cols)
        sql = f"INSERT INTO {qname} ({col_list}) VALUES ({placeholders})"

        try:
            cur.execute(f"SET IDENTITY_INSERT {qname} ON")
        except Exception:
            pass

        try:
            for row in reader:
                values = [None if v == NULL_SENTINEL else v for v in (row[c] for c in cols)]
                try:
                    cur.execute(sql, values)
                    rows_loaded += 1
                except Exception as exc:
                    log.warning("Row insert failed in %s: %s", qname, exc)
                    if strict:
                        raise
            conn.commit()
        finally:
            try:
                cur.execute(f"SET IDENTITY_INSERT {qname} OFF")
                conn.commit()
            except Exception:
                pass

    return rows_loaded
