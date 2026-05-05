"""Parse CREATE TYPE statements into AliasTypeDescription or TableTypeDescription.

sqlglot does not support T-SQL CREATE TYPE syntax and falls back to ``exp.Command``.
Both forms are parsed via regex + targeted sqlglot column-def re-parsing.
"""

from __future__ import annotations

import re

import sqlglot
from sqlglot import expressions as exp

from tsql_util.parse.table_parser import _column_from_def
from tsql_util.schema import AliasTypeDescription, Column, TableTypeDescription

DEFAULT_SCHEMA = "dbo"

# Alias type: CREATE TYPE [schema.]name FROM base_type [NOT NULL | NULL]
_ALIAS_RE = re.compile(
    r"(?i)^\s*create\s+type\s+(?:(\w+)\.)?(\w+)\s+from\s+(.+?)(?:\s+(not\s+null|null))?\s*;?\s*$",
    re.DOTALL,
)

# TVP table type: CREATE TYPE [schema.]name AS TABLE (...)
_TVP_HEADER_RE = re.compile(
    r"(?i)create\s+type\s+(?:(\w+)\.)?(\w+)\s+as\s+table\s*\(",
    re.DOTALL,
)


def _raw_sql(node: exp.Expression) -> str:
    """Return the full SQL text of a node, regardless of whether it is Create or Command."""
    if isinstance(node, exp.Command):
        verb = node.args.get("this") or ""
        rest = node.args.get("expression") or ""
        return f"{verb}{rest}".strip().rstrip(";").strip()
    # exp.Create or anything else: render directly
    return node.sql(dialect="tsql").strip().rstrip(";").strip()


def _parse_tvp_columns(body: str) -> list[Column]:
    """Parse the column-definition block of a TVP by re-using sqlglot table parsing."""
    columns: list[Column] = []
    # Split on commas that are NOT inside parentheses (for types like numeric(28,12))
    depth = 0
    current: list[str] = []
    parts: list[str] = []
    for ch in body:
        if ch == "(":
            depth += 1
            current.append(ch)
        elif ch == ")":
            depth -= 1
            current.append(ch)
        elif ch == "," and depth == 0:
            parts.append("".join(current).strip())
            current = []
        else:
            current.append(ch)
    if current:
        tail = "".join(current).strip()
        if tail:
            parts.append(tail)

    for col_def_text in parts:
        col_def_text = col_def_text.strip()
        if not col_def_text:
            continue
        # Wrap in a synthetic CREATE TABLE so sqlglot can parse the column def
        synthetic = f"CREATE TABLE _t ({col_def_text})"
        parsed = sqlglot.parse(synthetic, dialect="tsql")
        if not parsed or parsed[0] is None:
            continue
        schema_node = parsed[0].this
        for defn in schema_node.expressions:
            if isinstance(defn, exp.ColumnDef):
                col, _ = _column_from_def(defn)
                columns.append(col)
    return columns


def parse_type(node: exp.Expression) -> AliasTypeDescription | TableTypeDescription:
    """Parse a CREATE TYPE statement into the appropriate description dataclass.

    Accepts both ``exp.Create`` (if sqlglot ever supports it) and ``exp.Command``
    (the current fallback for T-SQL CREATE TYPE).
    """
    raw = _raw_sql(node)
    upper = raw.upper()

    if not upper.lstrip().startswith("CREATE") or "TYPE" not in upper:
        raise ValueError(f"expected CREATE TYPE statement, got: {raw[:60]!r}")

    # Discriminate: TVP has "AS TABLE", alias has "FROM"
    if re.search(r"(?i)\bAS\s+TABLE\b", raw):
        return _parse_tvp(raw)
    return _parse_alias(raw)


def _parse_alias(raw: str) -> AliasTypeDescription:
    m = _ALIAS_RE.match(raw)
    if m is None:
        raise ValueError(f"Cannot parse alias CREATE TYPE: {raw!r}")
    schema = m.group(1) or DEFAULT_SCHEMA
    name = m.group(2)
    base_type = m.group(3).strip()
    nullability_clause = (m.group(4) or "").upper().strip()
    nullable = nullability_clause != "NOT NULL"
    return AliasTypeDescription(
        schema=schema,
        name=name,
        base_type=base_type,
        nullable=nullable,
    )


def _parse_tvp(raw: str) -> TableTypeDescription:
    hdr = _TVP_HEADER_RE.search(raw)
    if hdr is None:
        raise ValueError(f"Cannot parse TVP CREATE TYPE: {raw!r}")
    schema = hdr.group(1) or DEFAULT_SCHEMA
    name = hdr.group(2)

    # Extract body between outermost parentheses after the header
    start = hdr.end() - 1  # position of the opening '('
    depth = 0
    body_start = body_end = start
    for i, ch in enumerate(raw[start:], start=start):
        if ch == "(":
            depth += 1
            if depth == 1:
                body_start = i + 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                body_end = i
                break

    body = raw[body_start:body_end]
    columns = _parse_tvp_columns(body)
    return TableTypeDescription(
        schema=schema,
        name=name,
        columns=columns,
    )
