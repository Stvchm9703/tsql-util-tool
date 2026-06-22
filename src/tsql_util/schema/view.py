from dataclasses import dataclass, field


@dataclass
class ViewColumn:
    """One output column of a view, with best-effort structured provenance.

    `source_*` are populated when the column can be traced to a real base object
    (table or view); they are left empty for computed/expression/unresolved
    columns. `source_kind` is "table" | "view" | "synonym" | "" — where
    "synonym" means the nearest resolved source is a synonym whose base could not
    be back-traced, and "" means computed/unknown.
    """

    name: str
    source_schema: str = ""
    source_object: str = ""
    source_column: str = ""
    source_kind: str = ""  # "table" | "view" | "synonym" | ""


@dataclass
class ViewDescription:
    schema: str
    name: str
    body: str
    columns: list[ViewColumn] = field(default_factory=list)
    dependencies_references: list[str] = field(default_factory=list)

    @property
    def qualified_name(self) -> str:
        return f"{self.schema}.{self.name}"
