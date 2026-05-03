from dataclasses import dataclass, field
from typing import Literal


@dataclass
class IndexColumn:
    name: str
    direction: Literal["ASC", "DESC"] = "ASC"


@dataclass
class IndexDescription:
    schema: str
    table: str
    name: str
    unique: bool = False
    clustered: bool = False
    columns: list[IndexColumn] = field(default_factory=list)
    include: list[str] = field(default_factory=list)
    filter: str | None = None
    dependencies_references: list[str] = field(default_factory=list)

    @property
    def qualified_name(self) -> str:
        return f"{self.schema}.{self.name}"
