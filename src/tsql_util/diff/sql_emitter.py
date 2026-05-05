"""Emit ordered T-SQL ALTER/CREATE/DROP from diff change records."""

from __future__ import annotations

from typing import Any

from tsql_util.diff.index_diff import IndexAdded, IndexDropped, IndexReplaced
from tsql_util.diff.object_diff import ObjectAdded, ObjectDropped, ObjectReplaced
from tsql_util.diff.table_diff import (
    ColumnAdded,
    ColumnAltered,
    ColumnDropped,
    ConstraintAdded,
    ConstraintDropped,
    TableAdded,
    TableDropped,
)
from tsql_util.schema import Column, ConstraintType, TableDescription


def _q(s: str) -> str:
    return f"[{s}]"


def _col_type_fragment(col: Column) -> str:
    parts = [col.data_type]
    if col.identity is not None:
        parts.append(f"IDENTITY({col.identity.seed},{col.identity.increment})")
    parts.append("NULL" if col.nullable else "NOT NULL")
    if col.default is not None:
        parts.append(f"DEFAULT {col.default}")
    return " ".join(parts)


def _object_kind(obj: Any) -> str:
    from tsql_util.schema import (
        FunctionDescription,
        ProcedureDescription,
        SynonymDescription,
        ViewDescription,
    )

    if isinstance(obj, ViewDescription):
        return "VIEW"
    if isinstance(obj, ProcedureDescription):
        return "PROCEDURE"
    if isinstance(obj, FunctionDescription):
        return "FUNCTION"
    if isinstance(obj, SynonymDescription):
        return "SYNONYM"
    return "OBJECT"


def _drop_object(obj: Any) -> str:
    kind = _object_kind(obj)
    return f"DROP {kind} {_q(obj.schema)}.{_q(obj.name)};"


def _create_object(obj: Any) -> str:
    return obj.body.rstrip(";") + ";"


def _drop_index(idx: Any) -> str:
    return f"DROP INDEX {_q(idx.name)} ON {_q(idx.schema)}.{_q(idx.table)};"


def _create_index(idx: Any) -> str:
    unique = "UNIQUE " if idx.unique else ""
    clustered = "CLUSTERED " if idx.clustered else "NONCLUSTERED "
    cols = ", ".join(
        f"{_q(c.name)} {c.direction.upper()}" for c in idx.columns
    )
    sql = (
        f"CREATE {unique}{clustered}INDEX {_q(idx.name)}"
        f" ON {_q(idx.schema)}.{_q(idx.table)} ({cols})"
    )
    if idx.include:
        inc = ", ".join(_q(c) for c in idx.include)
        sql += f" INCLUDE ({inc})"
    if idx.filter:
        sql += f" WHERE {idx.filter}"
    return sql + ";"


def _drop_table(t: TableDescription) -> str:
    return f"DROP TABLE {_q(t.schema)}.{_q(t.name)};"


def _inline_constraint(con: Any) -> str | None:
    cols = ", ".join(_q(c) for c in con.columns)
    if con.type == ConstraintType.PRIMARY_KEY:
        clustered = " CLUSTERED" if con.clustered else " NONCLUSTERED"
        return f"CONSTRAINT {_q(con.name)} PRIMARY KEY{clustered} ({cols})"
    if con.type == ConstraintType.UNIQUE:
        return f"CONSTRAINT {_q(con.name)} UNIQUE ({cols})"
    if con.type == ConstraintType.FOREIGN_KEY and con.fk is not None:
        ref_cols = ", ".join(_q(c) for c in con.fk.ref_columns)
        return (
            f"CONSTRAINT {_q(con.name)} FOREIGN KEY ({cols})"
            f" REFERENCES {_q(con.fk.ref_schema)}.{_q(con.fk.ref_table)} ({ref_cols})"
            f" ON DELETE {con.fk.on_delete} ON UPDATE {con.fk.on_update}"
        )
    if con.type == ConstraintType.CHECK and con.expression is not None:
        return f"CONSTRAINT {_q(con.name)} CHECK ({con.expression})"
    return None


def _create_table(t: TableDescription) -> str:
    parts: list[str] = []
    for c in t.columns:
        parts.append(f"{_q(c.name)} {_col_type_fragment(c)}")
    for con in t.constraints:
        line = _inline_constraint(con)
        if line is not None:
            parts.append(line)
    body = ",\n  ".join(parts)
    return f"CREATE TABLE {_q(t.schema)}.{_q(t.name)} (\n  {body}\n);"


def emit_sql(changes: list[Any]) -> str:
    """Produce a single SQL migration string from a list of change records.

    Ordering: drops → column drops/alters → column adds → constraint drops →
    constraint adds → object/index creates.
    """
    drops: list[str] = []
    col_drops: list[str] = []
    col_alters: list[str] = []
    col_adds: list[str] = []
    con_drops: list[str] = []
    con_adds: list[str] = []
    creates: list[str] = []

    for c in changes:
        if isinstance(c, TableDropped):
            drops.append(_drop_table(c.table))
        elif isinstance(c, TableAdded):
            creates.append(_create_table(c.table))
        elif isinstance(c, ObjectDropped):
            drops.append(_drop_object(c.obj))
        elif isinstance(c, ObjectReplaced):
            drops.append(_drop_object(c.before))
            creates.append(_create_object(c.after))
        elif isinstance(c, ObjectAdded):
            creates.append(_create_object(c.obj))
        elif isinstance(c, IndexDropped):
            drops.append(_drop_index(c.index))
        elif isinstance(c, IndexReplaced):
            drops.append(_drop_index(c.before))
            creates.append(_create_index(c.after))
        elif isinstance(c, IndexAdded):
            creates.append(_create_index(c.index))
        elif isinstance(c, ColumnDropped):
            t = f"{_q(c.table.schema)}.{_q(c.table.name)}"
            col_drops.append(f"ALTER TABLE {t} DROP COLUMN {_q(c.column.name)};")
        elif isinstance(c, ColumnAltered):
            t = f"{_q(c.table.schema)}.{_q(c.table.name)}"
            col_alters.append(
                f"ALTER TABLE {t} ALTER COLUMN {_q(c.after.name)} {_col_type_fragment(c.after)};"
            )
        elif isinstance(c, ColumnAdded):
            t = f"{_q(c.table.schema)}.{_q(c.table.name)}"
            col_adds.append(
                f"ALTER TABLE {t} ADD {_q(c.column.name)} {_col_type_fragment(c.column)};"
            )
        elif isinstance(c, ConstraintDropped):
            t = f"{_q(c.table.schema)}.{_q(c.table.name)}"
            con_drops.append(f"ALTER TABLE {t} DROP CONSTRAINT {_q(c.constraint.name)};")
        elif isinstance(c, ConstraintAdded):
            t = f"{_q(c.table.schema)}.{_q(c.table.name)}"
            if c.constraint.type == ConstraintType.PRIMARY_KEY:
                cols = ", ".join(_q(col) for col in c.constraint.columns)
                clustered = " CLUSTERED" if c.constraint.clustered else " NONCLUSTERED"
                con_adds.append(
                    f"ALTER TABLE {t} ADD CONSTRAINT {_q(c.constraint.name)}"
                    f" PRIMARY KEY{clustered} ({cols});"
                )
            elif c.constraint.type == ConstraintType.UNIQUE:
                cols = ", ".join(_q(col) for col in c.constraint.columns)
                con_adds.append(
                    f"ALTER TABLE {t} ADD CONSTRAINT {_q(c.constraint.name)} UNIQUE ({cols});"
                )
            elif c.constraint.type == ConstraintType.FOREIGN_KEY:
                fk = c.constraint.fk
                cols = ", ".join(_q(col) for col in c.constraint.columns)
                ref_cols = ", ".join(_q(col) for col in fk.ref_columns)
                con_adds.append(
                    f"ALTER TABLE {t} ADD CONSTRAINT {_q(c.constraint.name)}"
                    f" FOREIGN KEY ({cols})"
                    f" REFERENCES {_q(fk.ref_schema)}.{_q(fk.ref_table)} ({ref_cols})"
                    f" ON DELETE {fk.on_delete} ON UPDATE {fk.on_update};"
                )
            elif c.constraint.type == ConstraintType.CHECK:
                con_adds.append(
                    f"ALTER TABLE {t} ADD CONSTRAINT {_q(c.constraint.name)}"
                    f" CHECK ({c.constraint.expression});"
                )

    all_parts = drops + col_drops + col_alters + col_adds + con_drops + con_adds + creates
    return "\n".join(all_parts)
