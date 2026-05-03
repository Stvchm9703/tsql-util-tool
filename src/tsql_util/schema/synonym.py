from dataclasses import dataclass, field


@dataclass
class SynonymDescription:
    schema: str
    name: str
    target_schema: str
    target_name: str
    dependencies_references: list[str] = field(default_factory=list)

    @property
    def qualified_name(self) -> str:
        return f"{self.schema}.{self.name}"
