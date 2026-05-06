"""Recreate database objects and reload CSV data from a description set."""

from __future__ import annotations

import csv
import logging
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from tsql_util.backup.data_dumper import NULL_SENTINEL
from tsql_util.describe import layout
from tsql_util.diff.loader import DescriptionSet, load_description_set
from tsql_util.parse.dependency import build_dependency_graph, topological_order

if TYPE_CHECKING:
    import pyodbc

log = logging.getLogger(__name__)


@dataclass
class RestoreEntry:
    name: str
    kind: str  # "table" | "view" | "procedure" | "function" | "synonym" | "type" | "data"
    description_path: str
    status: str  # "created" | "failed" | "loaded"
    error: str = ""
    rows: int = 0


@dataclass
class RestoreResult:
    created: list[str] = field(default_factory=list)
    failed: list[tuple[str, str]] = field(
        default_factory=list
    )  # (qualified_name, error)
    rows_loaded: dict[str, int] = field(default_factory=dict)
    entries: list[RestoreEntry] = field(default_factory=list)


def restore_from_directory(
    desc_dir: Path,
    conn: "pyodbc.Connection",
    *,
    strict: bool = False,
) -> RestoreResult:
    """Recreate all objects from description files, then reload CSV data."""
    ds = load_description_set(desc_dir)
    return restore_from_set(ds, desc_dir, conn, strict=strict)


@contextmanager
def _progress_ctx(total: int):
    """Yield (update_fn, set_desc_fn). No-op when rich is unavailable."""
    try:
        from rich.progress import (
            BarColumn,
            Progress,
            SpinnerColumn,
            TaskProgressColumn,
            TextColumn,
            TimeElapsedColumn,
        )
    except ImportError:

        def _noop_update(_desc: str) -> None:
            return None

        yield _noop_update
        return

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        TimeElapsedColumn(),
    ) as progress:
        task = progress.add_task("restore: starting", total=total)

        def _update(desc: str) -> None:
            progress.update(task, description=desc, advance=1)

        yield _update


def restore_from_set(
    ds: DescriptionSet,
    desc_dir: Path,
    conn: "pyodbc.Connection",
    *,
    strict: bool = False,
) -> RestoreResult:
    result = RestoreResult()

    all_objects: list[Any] = (
        list(ds.tables.values())
        + list(ds.views.values())
        + list(ds.procedures.values())
        + list(ds.functions.values())
        + list(ds.synonyms.values())
        + list(ds.types.values())
    )

    obj_map = {obj.qualified_name: obj for obj in all_objects}
    g = build_dependency_graph(all_objects)

    # Kind priority: tables > synonyms > types > views > functions > procedures.
    # Within each kind, sort by dependency graph (deps before dependents).
    kind_priority: list[tuple[str, list[Any]]] = [
        ("table", list(ds.tables.values())),
        ("synonym", list(ds.synonyms.values())),
        ("type", list(ds.types.values())),
        ("view", list(ds.views.values())),
        ("function", list(ds.functions.values())),
        ("procedure", list(ds.procedures.values())),
    ]
    try:
        full_order = topological_order(g)
        order_index = {qn: i for i, qn in enumerate(full_order)}
    except Exception:
        order_index = {obj.qualified_name: i for i, obj in enumerate(all_objects)}

    ordered_names: list[str] = []
    for _kind, kind_objs in kind_priority:
        kind_qns = [o.qualified_name for o in kind_objs]
        kind_qns.sort(key=lambda qn: order_index.get(qn, 1 << 30))
        ordered_names.extend(kind_qns)
    data_dir = desc_dir / "data"
    total_steps = len(ordered_names) + len(ds.tables)

    with _progress_ctx(total=total_steps) as update:
        for qn in ordered_names:
            obj = obj_map.get(qn)
            if obj is None:
                update(f"skip {qn}")
                continue
            kind = _object_kind(obj)
            desc_path = _description_path(obj, desc_dir)
            update(f"create [{kind}] {qn}")

            ddl = _object_ddl(obj)
            if not ddl:
                continue
            cur = conn.cursor()
            try:
                cur.execute(ddl)
                conn.commit()
                result.created.append(qn)
                result.entries.append(
                    RestoreEntry(
                        name=qn,
                        kind=kind,
                        description_path=str(desc_path),
                        status="created",
                    )
                )
            except Exception as exc:
                conn.rollback()
                err = str(exc)
                result.failed.append((qn, err))
                result.entries.append(
                    RestoreEntry(
                        name=qn,
                        kind=kind,
                        description_path=str(desc_path),
                        status="failed",
                        error=err,
                    )
                )
                log.warning("Failed to create %s: %s", qn, exc)
                if strict:
                    raise

        for qn, tbl in ds.tables.items():
            csv_path = data_dir / f"{tbl.schema}.{tbl.name}.csv"
            desc_path = layout.table_path(desc_dir, tbl.schema, tbl.name)
            if not csv_path.exists():
                update(f"skip data {qn}")
                continue
            update(f"load data {qn}")
            try:
                count = _load_csv(
                    conn, tbl.schema, tbl.name, csv_path, strict=strict
                )
                result.rows_loaded[qn] = count
                result.entries.append(
                    RestoreEntry(
                        name=qn,
                        kind="data",
                        description_path=str(csv_path),
                        status="loaded",
                        rows=count,
                    )
                )
            except Exception as exc:
                err = str(exc)
                result.failed.append((f"{qn} (data)", err))
                result.entries.append(
                    RestoreEntry(
                        name=qn,
                        kind="data",
                        description_path=str(csv_path),
                        status="failed",
                        error=err,
                    )
                )
                if strict:
                    raise

    return result


def _object_kind(obj: Any) -> str:
    from tsql_util.schema import (
        AliasTypeDescription,
        FunctionDescription,
        ProcedureDescription,
        SynonymDescription,
        TableDescription,
        TableTypeDescription,
        ViewDescription,
    )

    if isinstance(obj, TableDescription):
        return "table"
    if isinstance(obj, ViewDescription):
        return "view"
    if isinstance(obj, ProcedureDescription):
        return "procedure"
    if isinstance(obj, FunctionDescription):
        return "function"
    if isinstance(obj, SynonymDescription):
        return "synonym"
    if isinstance(obj, (AliasTypeDescription, TableTypeDescription)):
        return "type"
    return "object"


def _description_path(obj: Any, desc_dir: Path) -> Path:
    kind = _object_kind(obj)
    schema = getattr(obj, "schema", "")
    name = getattr(obj, "name", "")
    mapping = {
        "table": layout.table_path,
        "view": layout.view_path,
        "procedure": layout.procedure_path,
        "function": layout.function_path,
        "synonym": layout.synonym_path,
        "type": layout.type_path,
    }
    fn = mapping.get(kind)
    if fn is None:
        return desc_dir / f"{schema}.{name}.toml"
    return fn(desc_dir, schema, name)


def _object_ddl(obj: Any) -> str | None:
    from tsql_util.schema import (
        AliasTypeDescription,
        FunctionDescription,
        ProcedureDescription,
        SynonymDescription,
        TableDescription,
        TableTypeDescription,
        ViewDescription,
    )

    if isinstance(
        obj, (ViewDescription, ProcedureDescription, FunctionDescription)
    ):
        return obj.body
    if isinstance(obj, SynonymDescription):
        return (
            f"CREATE OR ALTER SYNONYM [{obj.schema}].[{obj.name}]"
            f" FOR [{obj.target_schema}].[{obj.target_name}];"
        )
    if isinstance(obj, AliasTypeDescription):
        null_str = "NULL" if obj.nullable else "NOT NULL"
        return f"CREATE OR ALTER TYPE [{obj.schema}].[{obj.name}] FROM {obj.base_type} {null_str};"
    if isinstance(obj, TableDescription):
        return _table_ddl(obj)
    return None


def _table_ddl(t: Any) -> str:
    from tsql_util.schema import ConstraintType

    parts: list[str] = []
    for col in t.columns:
        if col.computed:
            expr = col.computed
            if not (expr.startswith("(") and expr.endswith(")")):
                expr = f"({expr})"
            parts.append(f"  [{col.name}] AS {expr}")
            continue
        tokens = [f"[{col.name}]", col.data_type]
        if col.identity:
            tokens.append(
                f"IDENTITY({col.identity.seed},{col.identity.increment})"
            )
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
            # Rewrite PK name to be table-unique (avoids global PK name collisions
            # like multiple tables shipping a PK named "PK_Id").
            pk_name = f"pk_id_{t.name}"
            parts.append(
                f"  CONSTRAINT [{pk_name}] PRIMARY KEY{clustered} ({cols})"
            )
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
                values = [
                    None if v == NULL_SENTINEL else v
                    for v in (row[c] for c in cols)
                ]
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
