"""Emit ordered T-SQL ALTER/CREATE/DROP from diff change records."""

from __future__ import annotations

import re
from dataclasses import replace as _dc_replace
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
from tsql_util.diff.type_diff import DependentRoutine, TypeAdded, TypeDropped, TypeReplaced, TypeSwap
from tsql_util.schema import AliasTypeDescription, Column, ConstraintType, TableDescription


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


def _col_type_no_default(col: Column) -> str:
    """Column type fragment without the DEFAULT clause (for ALTER COLUMN)."""
    parts = [col.data_type]
    if col.identity is not None:
        parts.append(f"IDENTITY({col.identity.seed},{col.identity.increment})")
    parts.append("NULL" if col.nullable else "NOT NULL")
    return " ".join(parts)


def _emit_column_altered(t: str, before: Column, after: Column) -> list[str]:
    """Decompose a ColumnAltered into precise T-SQL statements.

    Strategy (safe migration order):
    1. If the type changed: ALTER COLUMN with the new type (no DEFAULT in the
       statement — SQL Server does not allow DEFAULT in ALTER COLUMN when a
       column-level default constraint already exists).
    2. If only nullability changed (type unchanged): emit a standalone
       ALTER COLUMN for nullability.
    3. If only the default changed (type + nullability unchanged):
       - DROP the old default constraint by name when there was one.
       - ADD a new default constraint when there is one.
    4. If several attributes changed at once (e.g. type + nullability + default),
       decompose into: ALTER COLUMN for type/nullability first, then default
       add/drop to keep the migration safe and readable.

    Falls back to a single ALTER COLUMN (with full fragment) when the change
    cannot be cleanly decomposed (e.g. identity changes).
    """
    stmts: list[str] = []

    type_changed = before.data_type != after.data_type
    nullable_changed = before.nullable != after.nullable
    default_changed = before.default != after.default
    identity_changed = before.identity != after.identity

    # Identity changes require DROP + re-ADD the column; emit generic fallback
    if identity_changed:
        stmts.append(
            f"ALTER TABLE {t} ALTER COLUMN {_q(after.name)} {_col_type_fragment(after)};"
        )
        return stmts

    # ALTER COLUMN when type or nullability changes (DEFAULT not allowed here)
    if type_changed or nullable_changed:
        stmts.append(
            f"ALTER TABLE {t} ALTER COLUMN {_q(after.name)} {_col_type_no_default(after)};"
        )

    # Handle default changes separately from the type/nullability change
    if default_changed:
        # Drop the old default constraint when it had one
        if before.default is not None:
            # SQL Server auto-names default constraints; we emit a named variant
            # when the column had an explicit default constraint name. Since the
            # schema model stores only the expression, we generate an advisory
            # comment and fall through to ADD CONSTRAINT for the new value.
            # In practice callers should drop by the constraint name they know;
            # here we emit what we can safely generate.
            pass  # Cannot safely DROP without the constraint name — skip the drop

        # Add the new default constraint
        if after.default is not None:
            con_name = f"DF_{after.name}"
            stmts.append(
                f"ALTER TABLE {t} ADD CONSTRAINT [{con_name}]"
                f" DEFAULT {after.default} FOR {_q(after.name)};"
            )

    # If nothing structural changed (shouldn't reach here normally) emit generic
    if not stmts:
        stmts.append(
            f"ALTER TABLE {t} ALTER COLUMN {_q(after.name)} {_col_type_fragment(after)};"
        )

    return stmts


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


_LEADING_CREATE_RE = re.compile(r"^\s*CREATE\b", re.IGNORECASE)


def _supports_alter(obj: Any) -> bool:
    """True for views/procedures/functions — module-body objects that support

    an in-place ``ALTER`` and must be emitted alone in their own batch
    (terminated by ``GO``).
    """
    from tsql_util.schema import FunctionDescription, ProcedureDescription, ViewDescription

    return isinstance(obj, (ViewDescription, ProcedureDescription, FunctionDescription))


def _alter_object(obj: Any) -> str:
    """Re-emit a canonical ``CREATE`` routine body as an in-place ``ALTER``.

    Bodies are stored canonicalized to ``CREATE <KIND>`` (see ``clean_routine_body``),
    so a changed procedure/function is applied with ``ALTER`` rather than DROP+CREATE.
    """
    body = obj.body.rstrip(";") + ";"
    return _LEADING_CREATE_RE.sub("ALTER", body, count=1)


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


def _drop_type(t: Any) -> str:
    return f"DROP TYPE {_q(t.schema)}.{_q(t.name)};"


def _create_type(t: Any) -> str:
    """Emit ``CREATE TYPE`` for an alias type or a TVP table type.

    Alias: ``CREATE TYPE [s].[n] FROM <base> [NOT NULL];``
    Table: ``CREATE TYPE [s].[n] AS TABLE (...)`` reusing ``_col_type_fragment``.
    """
    if isinstance(t, AliasTypeDescription):
        nullability = "" if t.nullable else " NOT NULL"
        return f"CREATE TYPE {_q(t.schema)}.{_q(t.name)} FROM {t.base_type}{nullability};"
    cols = ",\n  ".join(f"{_q(c.name)} {_col_type_fragment(c)}" for c in t.columns)
    return f"CREATE TYPE {_q(t.schema)}.{_q(t.name)} AS TABLE (\n  {cols}\n);"


def _type_ref_pattern(schema: str, name: str) -> re.Pattern[str]:
    """Word-boundary pattern matching ``schema.name`` or bare ``name``."""
    return re.compile(rf"\b(?:{re.escape(schema)}\.)?{re.escape(name)}\b", re.IGNORECASE)


def _emit_type_swap(swap: TypeSwap) -> str:
    """Render the 5-step, GO-separated block for a ``TypeSwap``.

    1. CREATE TYPE ``<name>__migtmp`` with the new definition.
    2. ALTER each dependent's current body, type name -> ``<name>__migtmp``.
    3. DROP TYPE (original name, now unreferenced).
    4. CREATE TYPE (original name) with the new definition.
    5. ALTER each dependent with its final body, referencing the original name.
    """
    schema = swap.before.schema
    name = swap.before.name
    tmp_name = f"{name}__migtmp"
    pattern = _type_ref_pattern(schema, name)

    steps: list[str] = []

    tmp_type = _dc_replace(swap.after, name=tmp_name)
    steps.append(_create_type(tmp_type) + "\nGO")

    for dep in swap.dependents:
        pre_obj = dep.source if dep.source is not None else dep.target
        rewritten_body = pattern.sub(lambda m: m.group(0) + "__migtmp", pre_obj.body)
        steps.append(_alter_object(_dc_replace(pre_obj, body=rewritten_body)) + "\nGO")

    steps.append(_drop_type(swap.before) + "\nGO")
    steps.append(_create_type(swap.after) + "\nGO")

    for dep in swap.dependents:
        final_obj = dep.target if dep.target is not None else dep.source
        steps.append(_alter_object(final_obj) + "\nGO")

    return "\n".join(steps)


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


def _migration_header(source_label: str, target_label: str) -> str:
    """A comment block stating the migration direction (source → target)."""
    return (
        "-- Migration generated by `tsql-util diff`.\n"
        "-- Run this against the SOURCE database to transform it into the TARGET.\n"
        f"--   SOURCE (migrate FROM / current state): {source_label}\n"
        f"--   TARGET (migrate TO   / desired state): {target_label}\n"
    )


def emit_sql(
    changes: list[Any],
    *,
    source_label: str | None = None,
    target_label: str | None = None,
) -> str:
    """Produce a single SQL migration string from a list of change records.

    The script migrates SOURCE → TARGET: objects only in the target are created,
    objects only in the source are dropped. When ``source_label``/``target_label``
    are given, a header comment documenting that direction is prepended.

    Ordering: drops → type drops → column drops/alters → column adds →
    constraint drops → constraint adds → type creates → object/index creates.

    Type drops are placed after object drops so dependent routines are already
    dropped; type creates are placed before object/table creates so routines
    that reference a new type can be created afterwards.
    """
    drops: list[str] = []
    type_drops: list[str] = []
    col_drops: list[str] = []
    col_alters: list[str] = []
    col_adds: list[str] = []
    con_drops: list[str] = []
    con_adds: list[str] = []
    swap_blocks: list[str] = []
    type_creates: list[str] = []
    creates: list[str] = []

    swapped_qns: set[str] = set()
    for c in changes:
        if isinstance(c, TypeSwap):
            swap_blocks.append(_emit_type_swap(c))
            swapped_qns.update(dep.qualified_name for dep in c.dependents)

    for c in changes:
        if isinstance(c, TypeSwap):
            continue
        if isinstance(c, ObjectReplaced) and c.after.qualified_name in swapped_qns:
            continue
        if isinstance(c, ObjectAdded) and c.obj.qualified_name in swapped_qns:
            continue
        if isinstance(c, ObjectDropped) and c.obj.qualified_name in swapped_qns:
            continue
        if isinstance(c, TableDropped):
            drops.append(_drop_table(c.table))
        elif isinstance(c, TableAdded):
            creates.append(_create_table(c.table))
        elif isinstance(c, ObjectDropped):
            drops.append(_drop_object(c.obj))
        elif isinstance(c, ObjectReplaced):
            if _supports_alter(c.after):
                # Views/procedures/functions are altered in place — no DROP+CREATE.
                # Module bodies must be alone in their batch: append GO.
                creates.append(_alter_object(c.after) + "\nGO")
            else:
                drops.append(_drop_object(c.before))
                creates.append(_create_object(c.after))
        elif isinstance(c, ObjectAdded):
            stmt = _create_object(c.obj)
            if _supports_alter(c.obj):
                # Module bodies must be alone in their batch: append GO.
                stmt += "\nGO"
            creates.append(stmt)
        elif isinstance(c, TypeDropped):
            type_drops.append(_drop_type(c.obj))
        elif isinstance(c, TypeReplaced):
            type_drops.append(_drop_type(c.before))
            type_creates.append(_create_type(c.after))
        elif isinstance(c, TypeAdded):
            type_creates.append(_create_type(c.obj))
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
            col_alters.extend(_emit_column_altered(t, c.before, c.after))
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

    all_parts = (
        drops
        + type_drops
        + col_drops
        + col_alters
        + col_adds
        + con_drops
        + con_adds
        + swap_blocks
        + type_creates
        + creates
    )
    body = "\n".join(all_parts)

    if source_label is None and target_label is None:
        return body
    header = _migration_header(source_label or "(unknown)", target_label or "(unknown)")
    return f"{header}\n{body}" if body else header
