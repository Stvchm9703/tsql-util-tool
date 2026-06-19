"""Shared body-text formatter for views, procedures, and functions.

Two responsibilities:

1. **Whitespace normalization** — tabs → 4 spaces, strip trailing whitespace,
   normalize line endings to ``\\n``. Always applied.
2. **Best-effort pretty-printing** — round-trip through ``sqlglot.transpile``
   when possible; on failure, fall back to a structural BEGIN/END re-indenter.

Callers opt out via ``pretty=False`` to keep raw author text (only normalized).
"""

from __future__ import annotations

import re

import sqlglot

INDENT = "    "  # 4 spaces


def normalize_whitespace(sql: str) -> str:
    """Tabs → 4 spaces, strip trailing whitespace per line, normalize newlines.

    Also collapses runs of 2+ consecutive blank lines into a single blank line
    and strips leading/trailing blank lines. Guarantees no ``\\r`` characters
    and no trailing whitespace on any line remain in the output.

    Always safe to call — no semantic changes, only whitespace.
    """
    sql = sql.replace("\r\n", "\n").replace("\r", "\n")
    sql = sql.expandtabs(4)
    lines = [line.rstrip() for line in sql.split("\n")]

    # Collapse runs of 2+ consecutive blank lines into a single blank line
    collapsed: list[str] = []
    blank_run = 0
    for line in lines:
        if line == "":
            blank_run += 1
            if blank_run <= 1:
                collapsed.append(line)
        else:
            blank_run = 0
            collapsed.append(line)

    # Strip leading and trailing blank lines
    result = "\n".join(collapsed).strip("\n")
    return result


_FIRST_TOKEN_RE = re.compile(r"^([A-Za-z_]+)")


def _structural_reindent(sql: str) -> str:
    """Re-indent based on BEGIN/END token nesting at line start.

    Heuristic: only adjusts indentation for lines whose first non-whitespace
    token is ``BEGIN`` or ``END``. ``CASE … END`` expressions are typically
    inline so their ``END`` rarely starts a line; the heuristic tolerates that.
    """
    lines = sql.split("\n")
    out: list[str] = []
    depth = 0
    for line in lines:
        stripped = line.lstrip()
        if not stripped:
            out.append("")
            continue
        m = _FIRST_TOKEN_RE.match(stripped)
        first = m.group(1).upper() if m else ""
        if first == "END":
            depth = max(0, depth - 1)
        out.append(INDENT * depth + stripped)
        if first == "BEGIN":
            depth += 1
    return "\n".join(out)


def format_body(sql: str, *, pretty: bool = True) -> str:
    """Format a T-SQL body.

    With ``pretty=True`` (default): tries ``sqlglot.transpile`` for a structured
    pretty-print, otherwise falls back to a structural BEGIN/END re-indenter.
    Either way, output is whitespace-normalized.

    With ``pretty=False``: only whitespace is normalized — useful when round-trip
    fidelity matters more than formatting.
    """
    if not sql.strip():
        return ""

    if not pretty:
        return normalize_whitespace(sql)

    try:
        result = sqlglot.transpile(sql, read="tsql", write="tsql", pretty=True)
        if result and result[0].strip():
            return normalize_whitespace(result[0])
    except Exception:  # noqa: BLE001 — sqlglot is best-effort here
        pass

    return _structural_reindent(normalize_whitespace(sql))


# Canonical leading verb for view/procedure/function definitions. Storing every
# routine as a plain `CREATE <KIND>` — regardless of whether it was scripted as
# CREATE, ALTER, or CREATE OR ALTER — lets the diff compare bodies without false
# positives and lets the migration emitter rewrite the verb deterministically.
_ROUTINE_HEADER_RE = re.compile(
    r"^\s*(?:CREATE\s+OR\s+ALTER|CREATE|ALTER)\s+(PROC(?:EDURE)?|FUNCTION|VIEW)\b",
    re.IGNORECASE,
)
_CANONICAL_KEYWORD = {
    "PROC": "PROCEDURE",
    "PROCEDURE": "PROCEDURE",
    "FUNCTION": "FUNCTION",
    "VIEW": "VIEW",
}


def canonicalize_create(sql: str) -> str:
    """Rewrite a leading ``CREATE OR ALTER`` / ``ALTER`` routine header to ``CREATE``.

    Also normalizes ``PROC`` → ``PROCEDURE``. Returns the text unchanged when it
    does not begin with a recognizable view/procedure/function header (e.g. when a
    comment precedes it).
    """
    m = _ROUTINE_HEADER_RE.match(sql)
    if m is None:
        return sql
    keyword = _CANONICAL_KEYWORD[m.group(1).upper()]
    return f"CREATE {keyword}{sql[m.end():]}"


def clean_routine_body(sql: str, *, pretty: bool = True) -> str:
    """Format + canonicalize a view/procedure/function body for storage and diffing.

    Combines :func:`format_body` (whitespace normalization + optional pretty-print)
    with :func:`canonicalize_create`, so the same logical routine compares equal
    whether it was scripted as CREATE, ALTER, or CREATE OR ALTER.
    """
    return canonicalize_create(format_body(sql, pretty=pretty))
