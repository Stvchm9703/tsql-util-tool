"""Shared helper: extract schema-qualified object references from raw T-SQL."""

import re

# Match `FROM / JOIN / INTO / EXEC[UTE]  [schema.]name`
# Handles optional brackets around each identifier part.
_REF_RE = re.compile(
    r"\b(?:FROM|JOIN|INTO|EXEC|EXECUTE)\s+\[?([A-Za-z_]\w*)\]?\.\[?([A-Za-z_]\w*)\]?",
    re.IGNORECASE,
)


def extract_object_refs(sql: str, exclude: str) -> list[str]:
    """Return sorted list of schema.name references found in *sql*, minus *exclude*."""
    refs = {f"{m.group(1)}.{m.group(2)}" for m in _REF_RE.finditer(sql)}
    refs.discard(exclude)
    return sorted(refs)
