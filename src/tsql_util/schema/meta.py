from dataclasses import dataclass
from typing import Literal

# Current schema version produced by this tool.
# v2: view columns are stored as an array-of-tables (`[[view.columns]]`) carrying
# structured provenance (ViewColumn) instead of a bare list[str].
SCHEMA_VERSION: int = 2


@dataclass
class ToolMeta:
    schema_version: int
    backup_time: str  # ISO 8601 UTC
    source: Literal["parse", "backup"]
    sqlglot_version: str


@dataclass
class DatabaseMeta:
    name: str
    collation: str | None = None
    compatibility_level: int | None = None
    tool: ToolMeta | None = None
