"""Load a description directory into a DescriptionSet."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from tsql_util.describe import layout, reader
from tsql_util.schema import (
    AliasTypeDescription,
    DatabaseMeta,
    FunctionDescription,
    IndexDescription,
    ProcedureDescription,
    SynonymDescription,
    TableDescription,
    TableTypeDescription,
    ViewDescription,
)


@dataclass
class DescriptionSet:
    meta: DatabaseMeta | None = None
    tables: dict[str, TableDescription] = field(default_factory=dict)
    views: dict[str, ViewDescription] = field(default_factory=dict)
    procedures: dict[str, ProcedureDescription] = field(default_factory=dict)
    functions: dict[str, FunctionDescription] = field(default_factory=dict)
    indexes: dict[str, IndexDescription] = field(default_factory=dict)
    synonyms: dict[str, SynonymDescription] = field(default_factory=dict)
    types: dict[str, AliasTypeDescription | TableTypeDescription] = field(default_factory=dict)
    errors: list[tuple[Path, str]] = field(default_factory=list)

    @property
    def has_errors(self) -> bool:
        """Return True if any description file failed to parse."""
        return bool(self.errors)


def load_description_set(root: Path) -> DescriptionSet:
    """Walk a description directory and return a populated DescriptionSet."""
    ds = DescriptionSet()

    meta_path = layout.meta_path(root)
    if meta_path.exists():
        ds.meta = reader.read_meta(meta_path)

    for subdir, read_fn, target in [
        (layout.TABLES_DIR, reader.read_table, ds.tables),
        (layout.VIEWS_DIR, reader.read_view, ds.views),
        (layout.PROCEDURES_DIR, reader.read_procedure, ds.procedures),
        (layout.FUNCTIONS_DIR, reader.read_function, ds.functions),
        (layout.SYNONYMS_DIR, reader.read_synonym, ds.synonyms),
    ]:
        d = root / subdir
        if d.is_dir():
            for toml_file in sorted(d.glob("*.toml")):
                try:
                    obj = read_fn(toml_file)
                    target[obj.qualified_name] = obj
                except Exception as exc:
                    ds.errors.append((toml_file, repr(exc)))

    idx_dir = root / layout.INDEXES_DIR
    if idx_dir.is_dir():
        for toml_file in sorted(idx_dir.glob("*.toml")):
            try:
                obj = reader.read_index(toml_file)
                ds.indexes[obj.qualified_name] = obj
            except Exception as exc:
                ds.errors.append((toml_file, repr(exc)))

    types_dir = root / layout.TYPES_DIR
    if types_dir.is_dir():
        for toml_file in sorted(types_dir.glob("*.toml")):
            try:
                obj = reader.read_type(toml_file)
                ds.types[obj.qualified_name] = obj
            except Exception as exc:
                ds.errors.append((toml_file, repr(exc)))

    return ds
