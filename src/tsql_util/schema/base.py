from dataclasses import dataclass
from enum import StrEnum
from typing import Literal


@dataclass(frozen=True)
class Identifier:
    schema: str
    name: str

    @property
    def qualified(self) -> str:
        return f"{self.schema}.{self.name}"


@dataclass
class Identity:
    seed: int = 1
    increment: int = 1


@dataclass
class Column:
    name: str
    data_type: str
    nullable: bool = True
    default: str | None = None
    identity: Identity | None = None
    computed: str | None = None
    check: str | None = None
    # Set when the column carries an inline PRIMARY KEY / UNIQUE constraint with an
    # explicit CLUSTERED / NONCLUSTERED qualifier: True=CLUSTERED, False=NONCLUSTERED,
    # None=not an inline indexed constraint (or unspecified).
    is_clustered: bool | None = None


class ConstraintType(StrEnum):
    PRIMARY_KEY = "primary_key"
    UNIQUE = "unique"
    FOREIGN_KEY = "foreign_key"
    CHECK = "check"
    DEFAULT = "default"


@dataclass
class ForeignKeyRef:
    ref_schema: str
    ref_table: str
    ref_columns: list[str]
    on_delete: str = "NO ACTION"
    on_update: str = "NO ACTION"


@dataclass
class Constraint:
    type: ConstraintType
    name: str
    columns: list[str]
    clustered: bool | None = None
    fk: ForeignKeyRef | None = None
    expression: str | None = None  # for CHECK / DEFAULT


@dataclass
class Parameter:
    name: str  # includes leading @ for T-SQL
    data_type: str
    direction: Literal["in", "out", "inout"] = "in"
    default: str | None = None
