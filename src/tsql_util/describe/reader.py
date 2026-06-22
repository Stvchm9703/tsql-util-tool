"""TOML reader for description files (round-trips writer output)."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

from tsql_util.schema import (
    AliasTypeDescription,
    Column,
    Constraint,
    ConstraintType,
    DatabaseMeta,
    ForeignKeyRef,
    FunctionDescription,
    Identity,
    IndexColumn,
    IndexDescription,
    Parameter,
    ProcedureDescription,
    SynonymDescription,
    TableDescription,
    TableTypeDescription,
    ToolMeta,
    ViewColumn,
    ViewDescription,
)


def _load(path: Path) -> dict[str, Any]:
    with path.open("rb") as f:
        return tomllib.load(f)


def _column(d: dict) -> Column:
    identity = None
    if d.get("identity") is not None:
        ident = d["identity"]
        identity = Identity(seed=int(ident["seed"]), increment=int(ident["increment"]))
    return Column(
        name=d["name"],
        data_type=d["data_type"],
        nullable=bool(d["nullable"]),
        default=d.get("default"),
        identity=identity,
        computed=d.get("computed"),
        check=d.get("check"),
        is_clustered=d.get("is_clustered"),
    )


def _constraint(d: dict) -> Constraint:
    fk = None
    if "ref_table" in d:
        fk = ForeignKeyRef(
            ref_schema=d["ref_schema"],
            ref_table=d["ref_table"],
            ref_columns=list(d["ref_columns"]),
            on_delete=d["on_delete"],
            on_update=d["on_update"],
        )
    return Constraint(
        type=ConstraintType(d["type"]),
        name=d["name"],
        columns=list(d.get("columns", [])),
        clustered=d.get("clustered"),
        fk=fk,
        expression=d.get("expression"),
    )


def _parameter(d: dict) -> Parameter:
    return Parameter(
        name=d["name"],
        data_type=d["data_type"],
        direction=d.get("direction", "in"),
        default=d.get("default"),
    )


def read_meta(path: Path) -> DatabaseMeta:
    data = _load(path)
    db = data["database"]
    tool_data = data.get("tool")
    tool = None
    if tool_data is not None:
        tool = ToolMeta(
            schema_version=int(tool_data["schema_version"]),
            backup_time=tool_data["backup_time"],
            source=tool_data["source"],
            sqlglot_version=tool_data["sqlglot_version"],
        )
    return DatabaseMeta(
        name=db["name"],
        collation=db.get("collation"),
        compatibility_level=db.get("compatibility_level"),
        tool=tool,
    )


def read_table(path: Path) -> TableDescription:
    data = _load(path)
    tbl = data["table"]
    return TableDescription(
        schema=tbl["schema"],
        name=tbl["name"],
        columns=[_column(c) for c in tbl.get("columns", [])],
        constraints=[_constraint(k) for k in tbl.get("constraints", [])],
        dependencies_references=list(data.get("dependencies", {}).get("references", [])),
    )


def _view_column(item: Any) -> ViewColumn:
    """Parse one view column entry, tolerating the legacy `list[str]` shape.

    New shape: a table/dict with `name` plus optional `source_*`. Legacy shape: a
    bare string (incl. `"a.*"`) wrapped as `ViewColumn(name=s)` with empty provenance.
    """
    if isinstance(item, str):
        return ViewColumn(name=item)
    return ViewColumn(
        name=item["name"],
        source_schema=item.get("source_schema", ""),
        source_object=item.get("source_object", ""),
        source_column=item.get("source_column", ""),
        source_kind=item.get("source_kind", ""),
    )


def read_view(path: Path) -> ViewDescription:
    data = _load(path)
    v = data["view"]
    return ViewDescription(
        schema=v["schema"],
        name=v["name"],
        body=v["body"],
        columns=[_view_column(c) for c in v.get("columns", [])],
        dependencies_references=list(data.get("dependencies", {}).get("references", [])),
    )


def read_procedure(path: Path) -> ProcedureDescription:
    data = _load(path)
    p = data["procedure"]
    return ProcedureDescription(
        schema=p["schema"],
        name=p["name"],
        body=p["body"],
        parameters=[_parameter(prm) for prm in p.get("parameters", [])],
        dependencies_references=list(data.get("dependencies", {}).get("references", [])),
    )


def read_function(path: Path) -> FunctionDescription:
    data = _load(path)
    f = data["function"]
    return FunctionDescription(
        schema=f["schema"],
        name=f["name"],
        body=f["body"],
        parameters=[_parameter(prm) for prm in f.get("parameters", [])],
        return_type=f.get("return_type"),
        dependencies_references=list(data.get("dependencies", {}).get("references", [])),
    )


def read_index(path: Path) -> IndexDescription:
    data = _load(path)
    i = data["index"]
    return IndexDescription(
        schema=i["schema"],
        table=i["table"],
        name=i["name"],
        unique=bool(i["unique"]),
        clustered=bool(i["clustered"]),
        columns=[
            IndexColumn(name=c["name"], direction=c["direction"]) for c in i.get("columns", [])
        ],
        include=list(i.get("include", [])),
        filter=i.get("filter"),
        dependencies_references=list(data.get("dependencies", {}).get("references", [])),
    )


def read_synonym(path: Path) -> SynonymDescription:
    data = _load(path)
    s = data["synonym"]
    return SynonymDescription(
        schema=s["schema"],
        name=s["name"],
        target_schema=s["target_schema"],
        target_name=s["target_table"],  # file uses target_table, dataclass uses target_name
        dependencies_references=list(data.get("dependencies", {}).get("references", [])),
    )


def read_type(path: Path) -> AliasTypeDescription | TableTypeDescription:
    data = _load(path)
    ty = data["type"]
    kind = ty["kind"]
    if kind == "alias":
        return AliasTypeDescription(
            schema=ty["schema"],
            name=ty["name"],
            base_type=ty["base_type"],
            nullable=bool(ty["nullable"]),
            kind="alias",
        )
    if kind == "table":
        return TableTypeDescription(
            schema=ty["schema"],
            name=ty["name"],
            columns=[_column(c) for c in ty.get("columns", [])],
            kind="table",
            dependencies_references=list(data.get("dependencies", {}).get("references", [])),
        )
    raise ValueError(f"unknown type kind: {kind!r}")
