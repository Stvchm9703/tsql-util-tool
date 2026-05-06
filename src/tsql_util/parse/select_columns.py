"""Best-effort column-name extractor for T-SQL view bodies (FR-2).

Used as a fallback when sqlglot's AST does not yield column names from the
view's SELECT (e.g. legacy bodies that fall back to ``exp.Command``). The
extractor is intentionally lenient: when an item cannot be resolved to a name
it is skipped, so the result is "every column we could name" rather than
"every column the view returns".

Pipeline:

1. Mask string literals and comments so commas / keywords inside them don't
   break tokenization (positions preserved by replacing with spaces).
2. Locate the outer SELECT by scanning at parenthesis depth 0, after any
   ``WITH ... cte AS ( ... )`` definitions.
3. Slice out the select list between that SELECT and its matching FROM at
   the same depth.
4. Split on top-level commas (depth-aware).
5. Resolve each item to a column name via alias rules.
"""

from __future__ import annotations

import re

_IDENT = r"\[[^\]]+\]|[A-Za-z_][\w]*"
_ALIAS_AS_RE = re.compile(rf"^(.*)\bAS\s+({_IDENT})\s*$", re.IGNORECASE | re.DOTALL)
_ALIAS_EQ_RE = re.compile(rf"^\s*({_IDENT})\s*=\s*(.+)$", re.DOTALL)
_BARE_CHAIN_RE = re.compile(
    rf"^\s*(?:({_IDENT})\.)?(?:({_IDENT})\.)?({_IDENT})\s*$"
)
_TBL_STAR_RE = re.compile(rf"^\s*({_IDENT})\s*\.\s*\*\s*$")


def _unbracket(name: str) -> str:
    name = name.strip()
    if name.startswith("[") and name.endswith("]"):
        return name[1:-1]
    return name


def _mask_strings_and_comments(sql: str) -> str:
    """Replace string-literal and comment bodies with spaces (positions preserved).

    Keeps the outer quote/comment delimiters in place so the masked text still
    *looks* like SQL — only the interior is blanked out.
    """
    out = list(sql)
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        # line comment: -- to end of line
        if ch == "-" and i + 1 < n and sql[i + 1] == "-":
            j = sql.find("\n", i)
            if j == -1:
                j = n
            for k in range(i, j):
                out[k] = " " if sql[k] != "\n" else "\n"
            i = j
            continue
        # block comment: /* ... */
        if ch == "/" and i + 1 < n and sql[i + 1] == "*":
            j = sql.find("*/", i + 2)
            if j == -1:
                j = n
            else:
                j += 2
            for k in range(i, j):
                out[k] = " " if sql[k] != "\n" else "\n"
            i = j
            continue
        # string literal: '...' with '' for embedded apostrophes
        if ch == "'":
            j = i + 1
            while j < n:
                if sql[j] == "'" and j + 1 < n and sql[j + 1] == "'":
                    j += 2
                    continue
                if sql[j] == "'":
                    j += 1
                    break
                j += 1
            for k in range(i + 1, j - 1):
                out[k] = " " if sql[k] != "\n" else "\n"
            i = j
            continue
        i += 1
    return "".join(out)


def _strip_create_view_header(sql: str) -> str:
    """Return the substring after ``CREATE [OR ALTER] VIEW name [WITH …] AS``."""
    m = re.search(
        r"CREATE\s+(?:OR\s+ALTER\s+)?VIEW\s+[^\n]*?\bAS\b",
        sql,
        re.IGNORECASE | re.DOTALL,
    )
    return sql[m.end():] if m else sql


def _find_outer_select_list(masked: str) -> str | None:
    """Locate the outer SELECT's column-list text (between SELECT and its FROM).

    Walks the masked body at paren depth 0, tracking a CTE prelude (``WITH …``)
    so the SELECT *inside* each CTE definition is ignored.
    """
    depth = 0
    n = len(masked)
    i = 0
    select_starts: list[int] = []
    select_ends: list[int] = []  # FROM positions matching each top-level SELECT
    word_re = re.compile(r"[A-Za-z_]\w*")
    while i < n:
        ch = masked[i]
        if ch == "(":
            depth += 1
            i += 1
            continue
        if ch == ")":
            depth -= 1
            i += 1
            continue
        if depth == 0 and ch.isalpha():
            m = word_re.match(masked, i)
            if m:
                w = m.group(0).upper()
                if w == "SELECT":
                    select_starts.append(m.end())
                    select_ends.append(-1)
                elif w == "FROM" and select_starts and select_ends[-1] == -1:
                    select_ends[-1] = m.start()
                i = m.end()
                continue
        i += 1
    if not select_starts:
        return None
    # Take the LAST top-level SELECT (post-CTE outer query).
    start = select_starts[-1]
    end = select_ends[-1]
    if end == -1:
        # SELECT without a FROM (rare for a view, but possible: "SELECT 1 AS x")
        end = n
    return masked[start:end]


def _split_top_level(text: str) -> list[str]:
    """Split on top-level commas (paren-aware). Brackets `[…]` are atomic."""
    out: list[str] = []
    depth = 0
    buf: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "[":
            j = text.find("]", i)
            if j == -1:
                j = n
            else:
                j += 1
            buf.append(text[i:j])
            i = j
            continue
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            out.append("".join(buf))
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    if buf:
        out.append("".join(buf))
    return [s.strip() for s in out if s.strip()]


def _resolve_item(item: str) -> str | None:
    """Resolve one select-list item to a column name, or None if unnamed."""
    # `*` or `tbl.*` — pass through literal so a higher layer can expand.
    if item.strip() == "*":
        return "*"
    m = _TBL_STAR_RE.match(item)
    if m:
        return f"{_unbracket(m.group(1))}.*"

    # `expr AS alias` — last AS at top level (item already paren-balanced by splitter).
    m = _ALIAS_AS_RE.match(item.strip())
    if m:
        return _unbracket(m.group(2))

    # `alias = expression` — but only when the LHS is a bare identifier.
    m = _ALIAS_EQ_RE.match(item)
    if m and "." not in m.group(1) and "(" not in m.group(1):
        return _unbracket(m.group(1))

    # Bare `[schema.]?[table.]?col`
    m = _BARE_CHAIN_RE.match(item)
    if m:
        return _unbracket(m.group(3))

    return None


def extract_view_columns(sql: str) -> list[str]:
    """Best-effort column-list extraction from a CREATE VIEW body.

    Items resolving to ``*`` or ``tbl.*`` are returned literal so the caller
    can expand them against the parsed table set. Items the heuristic cannot
    name are silently dropped.
    """
    body = _strip_create_view_header(sql)
    masked = _mask_strings_and_comments(body)
    select_list = _find_outer_select_list(masked)
    if select_list is None:
        return []
    cols: list[str] = []
    for item in _split_top_level(select_list):
        name = _resolve_item(item)
        if name:
            cols.append(name)
    return cols
