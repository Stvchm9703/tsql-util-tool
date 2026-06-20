"""Path conventions and filename utilities for the migrate module."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path

CONFIG_FILENAME = "migrate.toml"
MIGRATIONS_DIRNAME = "migrations"
SCHEMA_FILENAME = "schema.sql"
DEFAULT_TRACKING_SCHEMA = "dbo"
DEFAULT_TRACKING_TABLE = "__migrations"


def config_path(root: Path) -> Path:
    return root / CONFIG_FILENAME


def migrations_dir(root: Path) -> Path:
    return root / MIGRATIONS_DIRNAME


def schema_path(root: Path) -> Path:
    return root / SCHEMA_FILENAME


def make_version(now: datetime | None = None) -> str:
    """Return a UTC timestamp string in the format YYYYMMDD_HHMMSS."""
    if now is None:
        now = datetime.now(UTC)
    return now.strftime("%Y%m%d_%H%M%S")


def slugify(name: str) -> str:
    """Convert a name to a lowercase, underscore-separated slug."""
    lowered = name.lower()
    replaced = re.sub(r"[^a-z0-9]+", "_", lowered)
    stripped = replaced.strip("_")
    return stripped if stripped else "migration"


def make_filename(version: str, name: str) -> str:
    """Return a migration filename: <version>_<slug>.sql."""
    return f"{version}_{slugify(name)}.sql"


_FILENAME_RE = re.compile(r"^(\d{8}_\d{6})_(.+)\.sql$")


def parse_filename(filename: str) -> tuple[str, str] | None:
    """Parse a migration filename; return (version, name) or None if not matching."""
    m = _FILENAME_RE.match(filename)
    if m is None:
        return None
    return m.group(1), m.group(2)
