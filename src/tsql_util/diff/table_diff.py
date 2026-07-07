"""Column-level and constraint-level diff for TableDescription pairs."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from tsql_util.schema import Column, Constraint, ConstraintType, Identifier, TableDescription


@dataclass
class ColumnAdded:
    table: Identifier
    column: Column


@dataclass
class ColumnDropped:
    table: Identifier
    column: Column


@dataclass
class ColumnAltered:
    table: Identifier
    before: Column
    after: Column


@dataclass
class ConstraintAdded:
    table: Identifier
    constraint: Constraint


@dataclass
class ConstraintDropped:
    table: Identifier
    constraint: Constraint


@dataclass
class TableAdded:
    table: TableDescription


@dataclass
class TableDropped:
    table: TableDescription


TableChange = (
    ColumnAdded
    | ColumnDropped
    | ColumnAltered
    | ConstraintAdded
    | ConstraintDropped
    | TableAdded
    | TableDropped
)


def _normalize_expression(expr: str) -> str:
    """Normalize whitespace and lowercase a CHECK expression for comparison."""
    return re.sub(r"\s+", " ", expr.strip()).lower()


_AUTO_NAME_RE = re.compile(r"^(PK|FK|UQ|DF|CK)__.+__[0-9A-Fa-f]{8}$")


def _structural_key(con: Constraint) -> Any:
    """Return a hashable structural identity key for a constraint.

    Two constraints with the same structural key are logically identical even
    if their auto-generated names differ (e.g. SQL Server hash suffixes like
    PK__Table__3214EC07CF287F50 vs PK__Table__3214EC07AB123456).
    """
    ctype = con.type
    if ctype == ConstraintType.PRIMARY_KEY or ctype == ConstraintType.UNIQUE:
        return (ctype, tuple(con.columns), con.clustered)
    if ctype == ConstraintType.FOREIGN_KEY and con.fk is not None:
        return (
            ctype,
            tuple(con.columns),
            con.fk.ref_schema,
            con.fk.ref_table,
            tuple(con.fk.ref_columns),
            con.fk.on_delete,
            con.fk.on_update,
        )
    if ctype == ConstraintType.CHECK and con.expression is not None:
        return (ctype, _normalize_expression(con.expression))
    # Fallback: use the name so genuinely unnamed/unrecognised constraints still diff
    return (ctype, con.name)


def diff_tables(a: TableDescription, b: TableDescription) -> list[TableChange]:
    """Return ordered list of changes between two TableDescription snapshots."""
    ident = Identifier(schema=b.schema, name=b.name)
    changes: list[TableChange] = []

    a_cols = {c.name: c for c in a.columns}
    b_cols = {c.name: c for c in b.columns}

    for name, col in a_cols.items():
        if name not in b_cols:
            changes.append(ColumnDropped(table=ident, column=col))

    for name, col in b_cols.items():
        if name not in a_cols:
            changes.append(ColumnAdded(table=ident, column=col))
        elif col != a_cols[name]:
            changes.append(ColumnAltered(table=ident, before=a_cols[name], after=col))

    # Key constraints by structural identity rather than name to avoid spurious
    # DROP + ADD for SQL Server auto-generated hash-suffix constraint names that
    # differ between environments but represent the same logical constraint.
    a_cons = {_structural_key(k): k for k in a.constraints}
    b_cons = {_structural_key(k): k for k in b.constraints}

    for key, con in a_cons.items():
        if key not in b_cons:
            # One-sided drop: suppress noise from SQL Server auto-generated
            # hash-suffix constraint names (e.g. FK__ReceiptRe__Print__53AD53A4)
            # that only exist on this side because of an environment-specific
            # regeneration, not a genuine structural change.
            if _AUTO_NAME_RE.match(con.name):
                continue
            changes.append(ConstraintDropped(table=ident, constraint=con))

    for key, con in b_cons.items():
        if key not in a_cons:
            if _AUTO_NAME_RE.match(con.name):
                continue
            changes.append(ConstraintAdded(table=ident, constraint=con))

    return changes
