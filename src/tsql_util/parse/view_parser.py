"""Body-preserving parser for T-SQL CREATE VIEW statements."""

import re

import sqlglot.expressions as exp

from tsql_util.parse._refs import extract_object_refs
from tsql_util.parse.body_format import clean_routine_body
from tsql_util.parse.select_columns import extract_view_columns
from tsql_util.parse.sqlglot_facade import parse_statements
from tsql_util.schema import ViewColumn, ViewDescription

DEFAULT_SCHEMA = "dbo"

_VIEW_NAME_RE = re.compile(
    r"(?:CREATE(?:\s+OR\s+ALTER)?|ALTER)\s+VIEW\s+"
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
            # `tbl.*` shows up as Column(this=Star, table=tbl); preserve the prefix
            # so the orchestrator's post-pass can expand it against parsed tables.
            if isinstance(col_expr.this, exp.Star):
                tbl = col_expr.args.get("table")
                tbl_name = tbl.name if tbl is not None and hasattr(tbl, "name") else ""
                cols.append(f"{tbl_name}.*" if tbl_name else "*")
            else:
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

    # AST path may yield no columns (Command fallback, complex CTE, etc.) — try the
    # regex-based extractor as a fallback. The AST path stays primary: when it
    # succeeds, its result is more authoritative because it sees scoping.
    if not columns:
        columns = extract_view_columns(sql)

    body = clean_routine_body(sql, pretty=pretty)
    self_qn = f"{schema}.{name}"
    deps = extract_object_refs(body, exclude=self_qn)
    # Name-only at parse time; literal `ipc.*` / `*` are preserved as the column
    # name so the AST resolver post-pass (expand_views) can expand them with
    # provenance against the full parsed object set.
    return ViewDescription(
        schema=schema,
        name=name,
        body=body,
        columns=[ViewColumn(name=c) for c in columns],
        dependencies_references=deps,
    )
