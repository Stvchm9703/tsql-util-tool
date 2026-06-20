"""Migration file parsing and rendering."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

from tsql_util.migrate import layout

_UP_RE = re.compile(r"^--\s*migrate:up\s*$", re.IGNORECASE)
_DOWN_RE = re.compile(r"^--\s*migrate:down\s*$", re.IGNORECASE)


def checksum_of(sql: str) -> str:
    """Return the SHA-256 hex digest of the given SQL string."""
    return hashlib.sha256(sql.encode("utf-8")).hexdigest()


def split_sections(text: str) -> tuple[str, str]:
    """Split migration file text into (up_sql, down_sql).

    Lines before the first marker are ignored.
    Each section is stripped of leading/trailing whitespace.
    If the down marker is absent, down_sql is an empty string.
    """
    up_lines: list[str] = []
    down_lines: list[str] = []
    state = "before"  # before | up | down

    for line in text.splitlines():
        if _UP_RE.match(line):
            state = "up"
            continue
        if _DOWN_RE.match(line):
            state = "down"
            continue
        if state == "up":
            up_lines.append(line)
        elif state == "down":
            down_lines.append(line)

    return "\n".join(up_lines).strip(), "\n".join(down_lines).strip()


@dataclass(frozen=True)
class Migration:
    version: str
    name: str
    path: Path
    up_sql: str
    down_sql: str

    @property
    def checksum(self) -> str:
        return checksum_of(self.up_sql)


def parse_migration_file(path: Path) -> Migration:
    """Parse a migration file; raise ValueError if the filename does not match."""
    parsed = layout.parse_filename(path.name)
    if parsed is None:
        raise ValueError(f"filename does not match migration pattern: {path.name!r}")
    version, name = parsed
    text = path.read_text(encoding="utf-8")
    up_sql, down_sql = split_sections(text)
    return Migration(version=version, name=name, path=path, up_sql=up_sql, down_sql=down_sql)


def render_blank(name: str) -> str:
    """Render a blank migration file with both markers."""
    return "-- migrate:up\n\n-- migrate:down\n"


def render_with_up(name: str, up_sql: str) -> str:
    """Render a migration file with the up section pre-filled."""
    return f"-- migrate:up\n{up_sql}\n\n-- migrate:down\n-- TODO: write the reverse of the above\n"
