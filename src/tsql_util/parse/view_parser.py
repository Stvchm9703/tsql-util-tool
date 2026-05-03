"""Body-preserving parser for T-SQL CREATE VIEW statements."""

from tsql_util.parse._refs import extract_object_refs
from tsql_util.parse.sqlglot_facade import parse_statements
from tsql_util.schema import ViewDescription

DEFAULT_SCHEMA = "dbo"


def parse_view_text(sql: str) -> ViewDescription:
    """Parse a CREATE VIEW statement, preserving the full raw SQL as *body*.

    Uses sqlglot to extract the view name and schema; the raw input is stored
    verbatim so no T-SQL specifics are lost.
    """
    stmt = parse_statements(sql)[0]
    # For CREATE VIEW, node.this is directly an exp.Table (no Schema wrapper).
    table_node = stmt.this
    db_ident = table_node.args.get("db")
    schema = db_ident.name if db_ident is not None else DEFAULT_SCHEMA
    name = table_node.name
    body = sql.strip()
    self_qn = f"{schema}.{name}"
    deps = extract_object_refs(body, exclude=self_qn)
    return ViewDescription(
        schema=schema,
        name=name,
        body=body,
        dependencies_references=deps,
    )
