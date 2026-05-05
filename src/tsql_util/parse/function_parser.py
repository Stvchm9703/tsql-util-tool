"""Body-preserving parser for T-SQL CREATE FUNCTION statements."""

import re

import sqlglot
import sqlglot.expressions as exp

from tsql_util.parse._refs import extract_object_refs
from tsql_util.parse.sqlglot_facade import parse_statements
from tsql_util.schema import FunctionDescription, Parameter

DEFAULT_SCHEMA = "dbo"

_RETURNS_RE = re.compile(r"\bRETURNS\s+([\w()\s,]+?)\s+(?:AS\b|BEGIN\b)", re.IGNORECASE)
_HEADER_RE = re.compile(
    r"CREATE\s+(?:OR\s+ALTER\s+)?FUNCTION\s+"
    r"(?:\[?[A-Za-z_]\w*\]?\.)?\[?[A-Za-z_]\w*\]?\s*"
    r"\(([^)]*)\)",  # parameter list inside parens
    re.IGNORECASE | re.DOTALL,
)
_PARAM_TOKEN_RE = re.compile(
    r"(@\w+)\s+([A-Za-z_][\w]*(?:\([^)]*\))?)",
    re.IGNORECASE,
)


def _format_body(sql: str) -> str:
    try:
        result = sqlglot.transpile(sql, read="tsql", write="tsql", pretty=True)
        return result[0] if result and result[0].strip() else sql.strip()
    except Exception:
        return sql.strip()


def parse_function_text(sql: str) -> FunctionDescription:
    """Parse a CREATE FUNCTION statement, preserving the full raw SQL as *body*.

    Uses sqlglot to extract name, schema, and parameters; falls back to regex
    when the AST shape does not provide parameter information.
    """
    schema = DEFAULT_SCHEMA
    name = ""
    parameters: list[Parameter] = []

    stmts: list = []
    try:
        stmts = parse_statements(sql)
    except Exception:  # noqa: BLE001 — body-preserving; rely on regex below
        stmts = []

    for stmt in stmts:
        if not isinstance(stmt, exp.Create):
            continue
        if str(stmt.args.get("kind", "")).upper() != "FUNCTION":
            continue

        udf_node = stmt.this  # exp.UserDefinedFunction
        if not hasattr(udf_node, "this"):
            break

        table_node = udf_node.this  # exp.Table
        db_ident = table_node.args.get("db") if hasattr(table_node, "args") else None
        schema = db_ident.name if db_ident else DEFAULT_SCHEMA
        name = table_node.name if hasattr(table_node, "name") else ""

        expressions = udf_node.expressions if hasattr(udf_node, "expressions") else []
        for col_def in expressions:
            if not isinstance(col_def, exp.ColumnDef):
                continue
            param_node = col_def.this  # exp.Parameter
            var_name = f"@{param_node.this.name}" if hasattr(param_node, "this") else ""
            kind_node = col_def.args.get("kind")
            data_type = kind_node.sql(dialect="tsql") if kind_node is not None else ""
            parameters.append(Parameter(name=var_name, data_type=data_type))
        break  # processed the CREATE FUNCTION node

    if not name:
        schema, name = _regex_extract_name(sql)

    if not parameters:
        parameters = _regex_extract_params(sql)

    return_type = _extract_return_type(sql)
    body = _format_body(sql)
    self_qn = f"{schema}.{name}"
    deps = extract_object_refs(body, exclude=self_qn)
    return FunctionDescription(
        schema=schema,
        name=name,
        body=body,
        parameters=parameters,
        return_type=return_type,
        dependencies_references=deps,
    )


def _regex_extract_name(sql: str) -> tuple[str, str]:
    m = re.search(
        r"CREATE\s+(?:OR\s+ALTER\s+)?FUNCTION\s+"
        r"(?:\[?([A-Za-z_]\w*)\]?\.)?\[?([A-Za-z_]\w*)\]?",
        sql,
        re.IGNORECASE,
    )
    if m:
        return m.group(1) or DEFAULT_SCHEMA, m.group(2)
    return DEFAULT_SCHEMA, ""


def _regex_extract_params(sql: str) -> list[Parameter]:
    m = _HEADER_RE.search(sql)
    if not m:
        return []
    return [
        Parameter(name=tok.group(1), data_type=tok.group(2).strip())
        for tok in _PARAM_TOKEN_RE.finditer(m.group(1))
    ]


def _extract_return_type(sql: str) -> str | None:
    m = _RETURNS_RE.search(sql)
    return m.group(1).strip() if m else None
