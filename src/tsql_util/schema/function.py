from dataclasses import dataclass, field

from .base import Parameter


@dataclass
class FunctionDescription:
    schema: str
    name: str
    body: str
    parameters: list[Parameter] = field(default_factory=list)
    return_type: str | None = None
    dependencies_references: list[str] = field(default_factory=list)

    @property
    def qualified_name(self) -> str:
        return f"{self.schema}.{self.name}"
