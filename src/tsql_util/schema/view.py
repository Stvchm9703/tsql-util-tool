from dataclasses import dataclass, field


@dataclass
class ViewDescription:
    schema: str
    name: str
    body: str
    dependencies_references: list[str] = field(default_factory=list)

    @property
    def qualified_name(self) -> str:
        return f"{self.schema}.{self.name}"
