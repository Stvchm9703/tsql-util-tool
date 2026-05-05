"""Body-preserving parser for T-SQL CREATE PROCEDURE statements."""

import re

import sqlglot
import sqlglot.expressions as exp

from tsql_util.parse._refs import extract_object_refs
from tsql_util.parse.sqlglot_facade import parse_statements
from tsql_util.schema import Parameter, ProcedureDescription

DEFAULT_SCHEMA = "dbo"

_HEADER_RE = re.compile(
    r"CREATE\s+(?:OR\s+ALTER\s+)?PROC(?:EDURE)?\s+"
    r"\(?(?:\[?[A-Za-z_]\w*\]?\.)?\[?[A-Za-z_]\w*\]?\)?"
    r"(.*?)\bAS\b",
    re.IGNORECASE | re.DOTALL,
)
_PARAM_TOKEN_RE = re.compile(
    r"(@\w+)\s+([A-Za-z_][\w]*(?:\([^)]*\))?)\s*(IN|READONLY|OUTPUT)?",
    re.IGNORECASE,
)


def _format_body(sql: str) -> str:
    try:
        result = sqlglot.transpile(sql, read="tsql", write="tsql", pretty=True)
        return result[0] if result and result[0].strip() else sql.strip()
    except Exception:
        return sql.strip()


def parse_procedure_text(sql: str) -> ProcedureDescription:
    """Parse a CREATE PROCEDURE statement, preserving the formatted SQL as *body*.

    sqlglot's tsql parser frequently bails on real-world procedure bodies (cursors,
    nested BEGIN TRY/CATCH, dynamic SQL, OUTPUT clauses, etc.). The parsed AST is
    only used to extract name + parameter list; the body itself is preserved as
    raw text. So we make AST extraction best-effort and always succeed via the
    regex fallback when sqlglot raises.
    """
    schema = DEFAULT_SCHEMA
    name = ""
    parameters: list[Parameter] = []

    stmts: list = []
    try:
        stmts = parse_statements(sql)
    except Exception:  # noqa: BLE001 — fall through to regex extraction
        stmts = []

    if stmts:
        stmt = stmts[0]
        sp_node = getattr(stmt, "this", None)
        if sp_node is not None and hasattr(sp_node, "this"):
            table_node = sp_node.this
            db_ident = (
                table_node.args.get("db")
                if hasattr(table_node, "args")
                else None
            )
            schema = db_ident.name if db_ident else DEFAULT_SCHEMA
            name = table_node.name if hasattr(table_node, "name") else ""

            expressions = sp_node.expressions if hasattr(sp_node, "expressions") else []
            for col_def in expressions:
                if not isinstance(col_def, exp.ColumnDef):
                    continue
                param_node = col_def.this
                var_name = (
                    f"@{param_node.this.name}"
                    if hasattr(param_node, "this")
                    else ""
                )
                kind_node = col_def.args.get("kind")
                output = col_def.args.get("output", "in")
                data_type = (
                    kind_node.sql(dialect="tsql") if kind_node is not None else ""
                )
                parameters.append(
                    Parameter(name=var_name, data_type=data_type, direction=output)
                )

    if not name:
        schema, name = _regex_extract_name(sql)

    if not parameters:
        parameters = _regex_extract_params(sql)

    body = _format_body(sql)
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
        Parameter(
            name=tok.group(1),
            data_type=tok.group(2).strip(),
            direction=tok.group(3) or "IN",
        )
        for tok in _PARAM_TOKEN_RE.finditer(m.group(1))
    ]
