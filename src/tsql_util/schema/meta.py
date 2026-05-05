from dataclasses import dataclass
from typing import Literal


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
