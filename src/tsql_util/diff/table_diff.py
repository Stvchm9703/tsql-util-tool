"""Column-level and constraint-level diff for TableDescription pairs."""

from __future__ import annotations

from dataclasses import dataclass

from tsql_util.schema import Column, Constraint, Identifier, TableDescription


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

    a_cons = {k.name: k for k in a.constraints}
    b_cons = {k.name: k for k in b.constraints}

    for name, con in a_cons.items():
        if name not in b_cons:
            changes.append(ConstraintDropped(table=ident, constraint=con))

    for name, con in b_cons.items():
        if name not in a_cons:
            changes.append(ConstraintAdded(table=ident, constraint=con))

    return changes
