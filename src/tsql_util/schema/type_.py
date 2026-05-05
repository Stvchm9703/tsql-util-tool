from dataclasses import dataclass, field

from .base import Column


@dataclass
class AliasTypeDescription:
    """Represents `CREATE TYPE name FROM <base_type>`."""

    schema: str
    name: str
    base_type: str
    nullable: bool = True
    kind: str = "alias"

    @property
    def qualified_name(self) -> str:
        return f"{self.schema}.{self.name}"


@dataclass
class TableTypeDescription:
    """Represents `CREATE TYPE name AS TABLE (...)` (T-SQL TVP)."""

    schema: str
    name: str
    columns: list[Column] = field(default_factory=list)
    kind: str = "table"
    dependencies_references: list[str] = field(default_factory=list)

    @property
    def qualified_name(self) -> str:
        return f"{self.schema}.{self.name}"
