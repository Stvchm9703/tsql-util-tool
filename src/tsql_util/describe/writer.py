"""TOML writer for description dataclasses (using tomlkit, with header comments)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import tomlkit
from tomlkit import aot, comment, document, inline_table, nl, string, table
from tomlkit.toml_document import TOMLDocument

from tsql_util.describe import layout
from tsql_util.parse.body_format import normalize_whitespace
from tsql_util.schema import (
    AliasTypeDescription,
    Column,
    Constraint,
    DatabaseMeta,
    FunctionDescription,
    IndexDescription,
    ProcedureDescription,
    SynonymDescription,
    TableDescription,
    TableTypeDescription,
    ViewColumn,
    ViewDescription,
)


def _write(doc: TOMLDocument, target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(tomlkit.dumps(doc), encoding="utf-8")
    return target


def _column_table(c: Column):
    col = table()
    col["name"] = c.name
    col["data_type"] = c.data_type
    col["nullable"] = c.nullable
    if c.default is not None:
        col["default"] = c.default
    if c.identity is not None:
        it = inline_table()
        it["seed"] = c.identity.seed
        it["increment"] = c.identity.increment
        col["identity"] = it
    if c.computed is not None:
        col["computed"] = c.computed
    if c.check is not None:
        col["check"] = c.check
    if c.is_clustered is not None:
        col["is_clustered"] = c.is_clustered
    return col


def _constraint_table(k: Constraint):
    ct = table()
    ct["type"] = k.type.value
    ct["name"] = k.name
    ct["columns"] = list(k.columns)
    if k.clustered is not None:
        ct["clustered"] = k.clustered
    if k.fk is not None:
        ct["ref_schema"] = k.fk.ref_schema
        ct["ref_table"] = k.fk.ref_table
        ct["ref_columns"] = list(k.fk.ref_columns)
        ct["on_delete"] = k.fk.on_delete
        ct["on_update"] = k.fk.on_update
    if k.expression is not None:
        ct["expression"] = k.expression
    return ct


def _view_column_table(c: ViewColumn):
    """Emit one `[[view.columns]]` table: `name` always; `source_*` only when set.

    Computed/unresolved columns stay a single `name = ...` line so diffs are quiet.
    """
    col = table()
    col["name"] = c.name
    if c.source_schema:
        col["source_schema"] = c.source_schema
    if c.source_object:
        col["source_object"] = c.source_object
    if c.source_column:
        col["source_column"] = c.source_column
    if c.source_kind:
        col["source_kind"] = c.source_kind
    return col


def write_meta(m: DatabaseMeta, root: Path) -> Path:
    doc = document()
    doc.add(comment("tsql-util description: database metadata"))
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    doc.add(comment(f"Generated: {now}"))
    doc.add(nl())

    db = table()
    db["name"] = m.name
    if m.collation is not None:
        db["collation"] = m.collation
    if m.compatibility_level is not None:
        db["compatibility_level"] = m.compatibility_level
    doc["database"] = db

    if m.tool is not None:
        tool = table()
        tool["schema_version"] = m.tool.schema_version
        tool["backup_time"] = m.tool.backup_time
        tool["source"] = m.tool.source
        tool["sqlglot_version"] = m.tool.sqlglot_version
        doc["tool"] = tool

    return _write(doc, layout.meta_path(root))


def _header(doc: TOMLDocument, label: str, qn: str, source_path: Path, parsed_at: str) -> None:
    doc.add(comment(f"{label}: {qn}"))
    doc.add(comment(f"Source: {source_path}"))
    doc.add(comment(f"Parsed: {parsed_at}"))
    doc.add(nl())


def write_table(t: TableDescription, root: Path, source_path: Path, parsed_at: str) -> Path:
    doc = document()
    _header(doc, "Table", t.qualified_name, source_path, parsed_at)

    tbl = table()
    tbl["schema"] = t.schema
    tbl["name"] = t.name
    cols = aot()
    for c in t.columns:
        cols.append(_column_table(c))
    tbl["columns"] = cols
    cons = aot()
    for k in t.constraints:
        cons.append(_constraint_table(k))
    tbl["constraints"] = cons
    doc["table"] = tbl

    deps = table()
    deps["references"] = list(t.dependencies_references)
    doc["dependencies"] = deps

    return _write(doc, layout.table_path(root, t.schema, t.name))


def write_view(v: ViewDescription, root: Path, source_path: Path, parsed_at: str) -> Path:
    doc = document()
    _header(doc, "View", v.qualified_name, source_path, parsed_at)

    vw = table()
    vw["schema"] = v.schema
    vw["name"] = v.name
    if v.columns:
        cols = aot()
        for c in v.columns:
            cols.append(_view_column_table(c))
        vw["columns"] = cols
    vw["body"] = string(normalize_whitespace(v.body), multiline=True)
    doc["view"] = vw

    deps = table()
    deps["references"] = list(v.dependencies_references)
    doc["dependencies"] = deps

    return _write(doc, layout.view_path(root, v.schema, v.name))


def write_procedure(p: ProcedureDescription, root: Path, source_path: Path, parsed_at: str) -> Path:
    doc = document()
    _header(doc, "Procedure", p.qualified_name, source_path, parsed_at)

    pr = table()
    pr["schema"] = p.schema
    pr["name"] = p.name
    params = aot()
    for prm in p.parameters:
        pt = table()
        pt["name"] = prm.name
        pt["data_type"] = prm.data_type
        pt["direction"] = prm.direction
        if prm.default is not None:
            pt["default"] = prm.default
        params.append(pt)
    pr["parameters"] = params
    pr["body"] = string(normalize_whitespace(p.body), multiline=True)
    doc["procedure"] = pr

    deps = table()
    deps["references"] = list(p.dependencies_references)
    doc["dependencies"] = deps

    return _write(doc, layout.procedure_path(root, p.schema, p.name))


def write_function(f: FunctionDescription, root: Path, source_path: Path, parsed_at: str) -> Path:
    doc = document()
    _header(doc, "Function", f.qualified_name, source_path, parsed_at)

    fn = table()
    fn["schema"] = f.schema
    fn["name"] = f.name
    if f.return_type is not None:
        fn["return_type"] = f.return_type
    params = aot()
    for prm in f.parameters:
        pt = table()
        pt["name"] = prm.name
        pt["data_type"] = prm.data_type
        pt["direction"] = prm.direction
        if prm.default is not None:
            pt["default"] = prm.default
        params.append(pt)
    fn["parameters"] = params
    fn["body"] = string(normalize_whitespace(f.body), multiline=True)
    doc["function"] = fn

    deps = table()
    deps["references"] = list(f.dependencies_references)
    doc["dependencies"] = deps

    return _write(doc, layout.function_path(root, f.schema, f.name))


def write_index(i: IndexDescription, root: Path, source_path: Path, parsed_at: str) -> Path:
    doc = document()
    _header(doc, "Index", i.qualified_name, source_path, parsed_at)

    idx = table()
    idx["schema"] = i.schema
    idx["table"] = i.table
    idx["name"] = i.name
    idx["unique"] = i.unique
    idx["clustered"] = i.clustered
    cols = aot()
    for ic in i.columns:
        ct = table()
        ct["name"] = ic.name
        ct["direction"] = ic.direction
        cols.append(ct)
    idx["columns"] = cols
    idx["include"] = list(i.include)
    if i.filter is not None:
        idx["filter"] = i.filter
    doc["index"] = idx

    deps = table()
    deps["references"] = list(i.dependencies_references)
    doc["dependencies"] = deps

    return _write(doc, layout.index_path(root, i.schema, i.table, i.name))


def write_alias_type(
    a: AliasTypeDescription, root: Path, source_path: Path, parsed_at: str
) -> Path:
    doc = document()
    doc.add(comment(f"Type: {a.qualified_name}"))
    doc.add(comment(f"Kind: {a.kind}"))
    doc.add(comment(f"Source: {source_path}"))
    doc.add(comment(f"Parsed: {parsed_at}"))
    doc.add(nl())

    ty = table()
    ty["kind"] = a.kind
    ty["schema"] = a.schema
    ty["name"] = a.name
    ty["base_type"] = a.base_type
    ty["nullable"] = a.nullable
    doc["type"] = ty

    return _write(doc, layout.type_path(root, a.schema, a.name))


def write_table_type(
    t: TableTypeDescription, root: Path, source_path: Path, parsed_at: str
) -> Path:
    doc = document()
    doc.add(comment(f"Type: {t.qualified_name}"))
    doc.add(comment(f"Kind: {t.kind}"))
    doc.add(comment(f"Source: {source_path}"))
    doc.add(comment(f"Parsed: {parsed_at}"))
    doc.add(nl())

    ty = table()
    ty["kind"] = t.kind
    ty["schema"] = t.schema
    ty["name"] = t.name
    cols = aot()
    for c in t.columns:
        cols.append(_column_table(c))
    ty["columns"] = cols
    doc["type"] = ty

    deps = table()
    deps["references"] = list(t.dependencies_references)
    doc["dependencies"] = deps

    return _write(doc, layout.type_path(root, t.schema, t.name))


def write_synonym(s: SynonymDescription, root: Path, source_path: Path, parsed_at: str) -> Path:
    doc = document()
    _header(doc, "Synonym", s.qualified_name, source_path, parsed_at)

    sy = table()
    sy["schema"] = s.schema
    sy["name"] = s.name
    sy["target_schema"] = s.target_schema
    sy["target_table"] = s.target_name
    doc["synonym"] = sy

    deps = table()
    deps["references"] = list(s.dependencies_references)
    doc["dependencies"] = deps

    return _write(doc, layout.synonym_path(root, s.schema, s.name))
