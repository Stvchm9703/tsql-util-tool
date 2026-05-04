"""Body-preserving parser for T-SQL CREATE VIEW statements."""

import sqlglot
import sqlglot.expressions as exp

from tsql_util.parse._refs import extract_object_refs
from tsql_util.parse.sqlglot_facade import parse_statements
from tsql_util.schema import ViewDescription

DEFAULT_SCHEMA = "dbo"


def _format_body(sql: str) -> str:
    try:
        result = sqlglot.transpile(sql, read="tsql", write="tsql", pretty=True)
        return result[0] if result and result[0].strip() else sql.strip()
    except Exception:
        return sql.strip()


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


def parse_view_text(sql: str) -> ViewDescription:
    """Parse a CREATE VIEW statement, preserving (and formatting) the full SQL as *body*."""
    stmt = parse_statements(sql)[0]
    table_node = stmt.this
    db_ident = table_node.args.get("db")
    schema = db_ident.name if db_ident is not None else DEFAULT_SCHEMA
    name = table_node.name
    body = _format_body(sql)
    columns = _extract_select_columns(stmt)
    self_qn = f"{schema}.{name}"
    deps = extract_object_refs(body, exclude=self_qn)
    return ViewDescription(
        schema=schema,
        name=name,
        body=body,
        columns=columns,
        dependencies_references=deps,
    )
