"""Convert a DescriptionSet into a plain-dict Jinja2 render context."""

from __future__ import annotations

from typing import Any

from tsql_util.diff.loader import DescriptionSet
from tsql_util.schema import AliasTypeDescription, TableTypeDescription


def _column_dict(c: Any) -> dict:
    d: dict = {
        "name": c.name,
        "data_type": c.data_type,
        "nullable": c.nullable,
        "default": c.default,
    }
    if c.identity is not None:
        d["identity"] = {"seed": c.identity.seed, "increment": c.identity.increment}
    if c.computed is not None:
        d["computed"] = c.computed
    if getattr(c, "check", None) is not None:
        d["check"] = c.check
    if getattr(c, "is_clustered", None) is not None:
        d["is_clustered"] = c.is_clustered
    return d


def _constraint_dict(k: Any) -> dict:
    d: dict = {"type": k.type.value, "name": k.name, "columns": list(k.columns)}
    if k.clustered is not None:
        d["clustered"] = k.clustered
    if k.fk is not None:
        d["ref_schema"] = k.fk.ref_schema
        d["ref_table"] = k.fk.ref_table
        d["ref_columns"] = list(k.fk.ref_columns)
        d["on_delete"] = k.fk.on_delete
        d["on_update"] = k.fk.on_update
    if k.expression is not None:
        d["expression"] = k.expression
    return d


def _param_dict(p: Any) -> dict:
    d: dict = {"name": p.name, "data_type": p.data_type, "direction": p.direction}
    if p.default is not None:
        d["default"] = p.default
    return d


def _table_dict(t: Any) -> dict:
    return {
        "schema": t.schema,
        "name": t.name,
        "qualified_name": t.qualified_name,
        "columns": [_column_dict(c) for c in t.columns],
        "constraints": [_constraint_dict(k) for k in t.constraints],
        "dependencies": list(t.dependencies_references),
    }


def _view_column_dict(c: Any) -> dict:
    return {
        "name": c.name,
        "source_schema": c.source_schema,
        "source_object": c.source_object,
        "source_column": c.source_column,
        "source_kind": c.source_kind,
    }


def _view_dict(v: Any) -> dict:
    return {
        "schema": v.schema,
        "name": v.name,
        "qualified_name": v.qualified_name,
        "columns": [_view_column_dict(c) for c in v.columns],
        "body": v.body,
        "dependencies": list(v.dependencies_references),
    }


def _proc_dict(p: Any) -> dict:
    return {
        "schema": p.schema,
        "name": p.name,
        "qualified_name": p.qualified_name,
        "parameters": [_param_dict(pr) for pr in p.parameters],
        "body": p.body,
        "dependencies": list(p.dependencies_references),
    }


def _func_dict(f: Any) -> dict:
    return {
        "schema": f.schema,
        "name": f.name,
        "qualified_name": f.qualified_name,
        "return_type": f.return_type,
        "parameters": [_param_dict(p) for p in f.parameters],
        "body": f.body,
        "dependencies": list(f.dependencies_references),
    }


def _index_dict(i: Any) -> dict:
    return {
        "schema": i.schema,
        "table": i.table,
        "name": i.name,
        "qualified_name": i.qualified_name,
        "unique": i.unique,
        "clustered": i.clustered,
        "columns": [{"name": c.name, "direction": c.direction} for c in i.columns],
        "include": list(i.include),
        "filter": i.filter,
    }


def _synonym_dict(s: Any) -> dict:
    return {
        "schema": s.schema,
        "name": s.name,
        "qualified_name": s.qualified_name,
        "target_schema": s.target_schema,
        "target_name": s.target_name,
    }


def _type_dict(t: Any) -> dict:
    d: dict = {
        "kind": t.kind,
        "schema": t.schema,
        "name": t.name,
        "qualified_name": t.qualified_name,
    }
    if isinstance(t, AliasTypeDescription):
        d["base_type"] = t.base_type
        d["nullable"] = t.nullable
    elif isinstance(t, TableTypeDescription):
        d["columns"] = [_column_dict(c) for c in t.columns]
    return d


def _meta_dict(m: Any) -> dict:
    if m is None:
        return {}
    d: dict = {"database": {"name": m.name}}
    if m.collation:
        d["database"]["collation"] = m.collation
    if m.compatibility_level:
        d["database"]["compatibility_level"] = m.compatibility_level
    if m.tool:
        d["tool"] = {
            "schema_version": m.tool.schema_version,
            "backup_time": m.tool.backup_time,
            "source": m.tool.source,
        }
    return d


def build_context(ds: DescriptionSet) -> dict[str, Any]:
    """Convert a DescriptionSet into a plain dict for Jinja2 rendering."""
    return {
        "meta": _meta_dict(ds.meta),
        "tables": [_table_dict(t) for t in ds.tables.values()],
        "views": [_view_dict(v) for v in ds.views.values()],
        "procedures": [_proc_dict(p) for p in ds.procedures.values()],
        "functions": [_func_dict(f) for f in ds.functions.values()],
        "indexes": [_index_dict(i) for i in ds.indexes.values()],
        "synonyms": [_synonym_dict(s) for s in ds.synonyms.values()],
        "types": [_type_dict(t) for t in ds.types.values()],
    }
