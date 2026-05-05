"""Body-preserving parser for T-SQL CREATE VIEW statements."""

import re

import sqlglot.expressions as exp

from tsql_util.parse._refs import extract_object_refs
from tsql_util.parse.body_format import format_body
from tsql_util.parse.sqlglot_facade import parse_statements
from tsql_util.schema import ViewDescription

DEFAULT_SCHEMA = "dbo"

_VIEW_NAME_RE = re.compile(
    r"CREATE\s+(?:OR\s+ALTER\s+)?VIEW\s+"
    r"(?:\[?([A-Za-z_]\w*)\]?\.)?\[?([A-Za-z_]\w*)\]?",
    re.IGNORECASE,
)


def _extract_select_columns(stmt: exp.Create) -> list[str]:
    select = stmt.args.get("expression")
    if not isinstance(select, exp.Select):
        return []
    cols: list[str] = []
    for col_expr in select.expressions:
        if isinstance(col_expr, exp.Alias):
            cols.append(col_expr.alias)
        elif isinstance(col_expr, exp.Column):
            cols.append(col_expr.name)
        elif isinstance(col_expr, exp.Star):
            cols.append("*")
    return cols


def parse_view_text(sql: str, *, pretty: bool = True) -> ViewDescription:
    """Parse a CREATE VIEW statement, preserving (and formatting) the full SQL as *body*.

    sqlglot may bail on complex SELECT bodies (PIVOT, CROSS APPLY edge cases, etc.).
    Since the body is preserved as raw text, name extraction falls back to regex
    when AST parsing fails — column-list extraction simply yields [] in that case.
    """
    schema = DEFAULT_SCHEMA
    name = ""
    columns: list[str] = []

    try:
        stmts = parse_statements(sql)
    except Exception:  # noqa: BLE001 — body-preserving fallback
        stmts = []

    if stmts:
        stmt = stmts[0]
        if isinstance(stmt, exp.Create):
            table_node = stmt.this
            db_ident = table_node.args.get("db") if hasattr(table_node, "args") else None
            schema = db_ident.name if db_ident is not None else DEFAULT_SCHEMA
            name = table_node.name if hasattr(table_node, "name") else ""
            columns = _extract_select_columns(stmt)

    if not name:
        m = _VIEW_NAME_RE.search(sql)
        if m:
            schema = m.group(1) or DEFAULT_SCHEMA
            name = m.group(2)

    body = format_body(sql, pretty=pretty)
    self_qn = f"{schema}.{name}"
    deps = extract_object_refs(body, exclude=self_qn)
    return ViewDescription(
        schema=schema,
        name=name,
        body=body,
        columns=columns,
        dependencies_references=deps,
    )
