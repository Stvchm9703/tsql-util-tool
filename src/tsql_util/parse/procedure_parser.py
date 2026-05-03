"""Body-preserving parser for T-SQL CREATE PROCEDURE statements."""

import re

import sqlglot.expressions as exp

from tsql_util.parse._refs import extract_object_refs
from tsql_util.parse.sqlglot_facade import parse_statements
from tsql_util.schema import Parameter, ProcedureDescription

DEFAULT_SCHEMA = "dbo"

# Regex fallback: capture `@name TYPE` tokens in the procedure header (between
# the procedure name and the `AS` keyword).
_HEADER_RE = re.compile(
    r"CREATE\s+(?:OR\s+ALTER\s+)?PROC(?:EDURE)?\s+"
    r"(?:\[?[A-Za-z_]\w*\]?\.)?\[?[A-Za-z_]\w*\]?"  # schema.name (optional schema)
    r"(.*?)\bAS\b",
    re.IGNORECASE | re.DOTALL,
)
_PARAM_TOKEN_RE = re.compile(
    r"(@\w+)\s+([A-Za-z_][\w]*(?:\([^)]*\))?)",
    re.IGNORECASE,
)


def parse_procedure_text(sql: str) -> ProcedureDescription:
    """Parse a CREATE PROCEDURE statement, preserving the full raw SQL as *body*.

    Attempts sqlglot AST extraction first; falls back to regex if the AST shape
    does not provide parameter information.
    """
    stmts = parse_statements(sql)
    schema = DEFAULT_SCHEMA
    name = ""
    parameters: list[Parameter] = []

    if stmts:
        stmt = stmts[0]
        sp_node = stmt.this  # exp.StoredProcedure
        if hasattr(sp_node, "this"):
            table_node = sp_node.this  # exp.Table
            db_ident = table_node.args.get("db") if hasattr(table_node, "args") else None
            schema = db_ident.name if db_ident else DEFAULT_SCHEMA
            name = table_node.name if hasattr(table_node, "name") else ""

            # Parameters are ColumnDef nodes with exp.Parameter as their identifier.
            expressions = sp_node.expressions if hasattr(sp_node, "expressions") else []
            for col_def in expressions:
                if not isinstance(col_def, exp.ColumnDef):
                    continue
                param_node = col_def.this  # exp.Parameter
                var_name = f"@{param_node.this.name}" if hasattr(param_node, "this") else ""
                kind_node = col_def.args.get("kind")
                data_type = kind_node.sql(dialect="tsql") if kind_node is not None else ""
                parameters.append(Parameter(name=var_name, data_type=data_type))

    if not name:
        # Pure regex fallback for name extraction
        schema, name = _regex_extract_name(sql)

    if not parameters:
        parameters = _regex_extract_params(sql)

    body = sql.strip()
    self_qn = f"{schema}.{name}"
    deps = extract_object_refs(body, exclude=self_qn)
    return ProcedureDescription(
        schema=schema,
        name=name,
        body=body,
        parameters=parameters,
        dependencies_references=deps,
    )


def _regex_extract_name(sql: str) -> tuple[str, str]:
    m = re.search(
        r"CREATE\s+(?:OR\s+ALTER\s+)?PROC(?:EDURE)?\s+"
        r"(?:\[?([A-Za-z_]\w*)\]?\.)\[?([A-Za-z_]\w*)\]?",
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
    header = m.group(1)
    return [
        Parameter(name=tok.group(1), data_type=tok.group(2).strip())
        for tok in _PARAM_TOKEN_RE.finditer(header)
    ]
