import re

import sqlglot
from sqlglot.expressions import Expression

DIALECT = "tsql"

# Line-anchored, case-insensitive `GO` batch separator (mirrors SSMS / sqlcmd behavior).
_GO_BATCH_RE = re.compile(r"(?im)^[ \t]*go[ \t]*(?:--.*)?$")


def split_batches(sql: str) -> list[str]:
    """Split a T-SQL script on `GO` batch separators (line-anchored, case-insensitive)."""
    parts = _GO_BATCH_RE.split(sql)
    return [p for p in (p.strip() for p in parts) if p]


def parse_statements(sql: str) -> list[Expression]:
    """Parse a T-SQL script into a flat list of sqlglot Expression nodes.

    Splits on `GO` first (sqlglot does not recognize T-SQL batch separators),
    then parses each batch with the `tsql` dialect.
    """
    out: list[Expression] = []
    for batch in split_batches(sql):
        for stmt in sqlglot.parse(batch, dialect=DIALECT):
            if stmt is not None:
                out.append(stmt)
    return out
