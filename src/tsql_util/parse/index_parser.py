"""Parse a sqlglot CREATE INDEX AST into an IndexDescription dataclass."""

import re

from sqlglot import expressions as exp

from tsql_util.schema import IndexColumn, IndexDescription

# Normalize `NOT <expr> IS NULL` → `<expr> IS NOT NULL` (sqlglot restructures the AST)
_NOT_IS_NULL_RE = re.compile(r"(?i)\bNOT\s+(\S+)\s+IS\s+NULL\b")

DEFAULT_SCHEMA = "dbo"

# sqlglot reports kind as "NONCLUSTERED INDEX", "CLUSTERED INDEX", or bare "INDEX"
_CLUSTERED_KINDS = {"CLUSTERED INDEX"}
_INDEX_KIND_RE = re.compile(r"\bINDEX\b", re.IGNORECASE)


def parse_index(node: exp.Create) -> IndexDescription:
    """Parse a sqlglot ``exp.Create`` node (CREATE INDEX) into an ``IndexDescription``."""
    kind = node.kind or ""
    if not _INDEX_KIND_RE.search(kind):
        raise ValueError(f"expected CREATE INDEX, got kind={kind!r}")

    clustered = kind.strip().upper() in _CLUSTERED_KINDS
    unique = bool(node.args.get("unique"))

    idx_node: exp.Index = node.this  # exp.Index
    name = idx_node.this.name  # Identifier → str

    table_node: exp.Table = idx_node.args.get("table")
    db_ident = table_node.args.get("db") if table_node is not None else None
    schema = db_ident.name if db_ident is not None else DEFAULT_SCHEMA
    table_name = table_node.name if table_node is not None else ""

    params: exp.IndexParameters | None = idx_node.args.get("params")
    columns: list[IndexColumn] = []
    if params is not None:
        for ordered in params.args.get("columns") or []:
            col_node = ordered.this if isinstance(ordered, exp.Ordered) else ordered
            col_name = col_node.this.name if hasattr(col_node, "this") else str(col_node)
            desc = ordered.args.get("desc") if isinstance(ordered, exp.Ordered) else False
            direction = "DESC" if desc else "ASC"
            columns.append(IndexColumn(name=col_name, direction=direction))

    filter_expr: str | None = None
    where_node = params.args.get("where") if params is not None else None
    if where_node is not None:
        # Render condition (strip leading WHERE keyword)
        raw = where_node.sql(dialect="tsql")
        condition = raw[len("WHERE ") :].strip() if raw.upper().startswith("WHERE ") else raw
        # sqlglot rewrites `Email IS NOT NULL` as `NOT Email IS NULL` — undo that normalization
        filter_expr = _NOT_IS_NULL_RE.sub(r"\1 IS NOT NULL", condition)

    deps = [f"{schema}.{table_name}"]

    return IndexDescription(
        schema=schema,
        table=table_name,
        name=name,
        unique=unique,
        clustered=clustered,
        columns=columns,
        filter=filter_expr,
        dependencies_references=deps,
    )
