"""Parse CREATE SYNONYM statements into SynonymDescription.

sqlglot does not support T-SQL CREATE SYNONYM syntax and falls back to ``exp.Command``.
The statement is parsed via regex.
"""

from __future__ import annotations

import re

from sqlglot import expressions as exp

from tsql_util.schema import SynonymDescription

DEFAULT_SCHEMA = "dbo"

# CREATE SYNONYM [schema.]name FOR [schema.]target
_SYNONYM_RE = re.compile(
    r"""(?ix)
       ^\s*create\s+synonym\s+
       ((?:\[[^\]]+\]|\w+)(?:\.(?:\[[^\]]+\]|\w+))*)
       \s+for\s+
       ((?:\[[^\]]+\]|\w+)(?:\.(?:\[[^\]]+\]|\w+))*)
       \s*;?\s*$
       """,
    re.DOTALL,
)


def _raw_sql(node: exp.Expression) -> str:
    """Return the full SQL text regardless of whether it is Create or Command."""
    if isinstance(node, exp.Command):
        verb = node.args.get("this") or ""
        rest = node.args.get("expression") or ""
        return f"{verb}{rest}".strip().rstrip(";").strip()
    return node.sql(dialect="tsql").strip().rstrip(";").strip()


def parse_synonym(node: exp.Expression) -> SynonymDescription:
    """Parse a CREATE SYNONYM statement into a ``SynonymDescription``."""
    raw = _raw_sql(node)
    upper = raw.upper()

    if not upper.lstrip().startswith("CREATE") or "SYNONYM" not in upper:
        raise ValueError(
            f"expected CREATE SYNONYM statement, got: {raw[:60]!r}"
        )

    m = _SYNONYM_RE.match(raw)
    if m is None:
        raise ValueError(f"Cannot parse CREATE SYNONYM: {raw!r}")

    schema_name = m.group(1)
    schema = ".".join(schema_name.split(".")[:-1]) or DEFAULT_SCHEMA
    name = schema_name.split(".")[-1]

    from_schema_name = m.group(2)
    target_schema = ".".join(from_schema_name.split(".")[:-1]) or DEFAULT_SCHEMA
    target_name = from_schema_name.split(".")[-1]

    deps = [f"{target_schema}.{target_name}"]

    return SynonymDescription(
        schema=schema,
        name=name,
        target_schema=target_schema,
        target_name=target_name,
        dependencies_references=deps,
    )
