"""Reusable pipeline for computing and emitting diff changes between two DescriptionSets."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from tsql_util.diff.index_diff import diff_indexes
from tsql_util.diff.loader import DescriptionSet, load_description_set
from tsql_util.diff.object_diff import diff_objects
from tsql_util.diff.sql_emitter import emit_sql
from tsql_util.diff.table_diff import TableAdded, TableDropped, diff_tables
from tsql_util.diff.type_diff import DependentRoutine, TypeReplaced, TypeSwap, diff_types


def _type_ref_pattern(schema: str, name: str) -> re.Pattern[str]:
    """Word-boundary pattern matching ``schema.name`` or bare ``name``.

    Used both to detect whether a routine references a type, and (in the emitter)
    to rewrite those references to a temporary type name. Word boundaries prevent
    false matches against a longer identifier that merely contains *name* as a
    substring (e.g. ``Money2Extra`` does not match ``Money2``).
    """
    return re.compile(rf"\b(?:{re.escape(schema)}\.)?{re.escape(name)}\b", re.IGNORECASE)


def _references_type(obj: Any, pattern: re.Pattern[str]) -> bool:
    """True when *obj* (a procedure/function) references the type matched by *pattern*.

    Checks each parameter's ``data_type`` and the routine ``body`` text.
    """
    if any(pattern.search(p.data_type) for p in getattr(obj, "parameters", [])):
        return True
    return bool(pattern.search(obj.body))


def _dependent_routines(
    schema: str, name: str, ds_source: DescriptionSet, ds_target: DescriptionSet
) -> list[DependentRoutine]:
    """Find procedures/functions (source set ∪ target set) referencing ``schema.name``.

    A routine counts as a dependent if either its source form or its target form
    (whichever exist) reference the type name.
    """
    pattern = _type_ref_pattern(schema, name)
    qns = (
        set(ds_source.procedures)
        | set(ds_target.procedures)
        | set(ds_source.functions)
        | set(ds_target.functions)
    )
    dependents: list[DependentRoutine] = []
    for qn in sorted(qns):
        src = ds_source.procedures.get(qn) or ds_source.functions.get(qn)
        tgt = ds_target.procedures.get(qn) or ds_target.functions.get(qn)
        if (src is not None and _references_type(src, pattern)) or (
            tgt is not None and _references_type(tgt, pattern)
        ):
            dependents.append(DependentRoutine(source=src, target=tgt))
    return dependents


def build_changes(ds_source: DescriptionSet, ds_target: DescriptionSet) -> list[Any]:
    """Compute all changes between *ds_source* and *ds_target*.

    Replicates the change-collection logic from the ``diff`` CLI command:
    per-table diff (with ``TableAdded``/``TableDropped`` for one-sided tables),
    then ``diff_objects`` over views, procedures, functions, then
    ``diff_indexes`` over indexes, then ``diff_types`` over alias/table types.

    Any ``TypeReplaced`` whose type is referenced by dependent routines (procedures
    or functions, in source and/or target) is replaced with a ``TypeSwap`` so the
    emitter can render the 5-step swap block instead of a plain DROP+CREATE.
    """
    changes: list[Any] = []
    for qn in set(ds_source.tables) | set(ds_target.tables):
        if qn in ds_source.tables and qn in ds_target.tables:
            changes.extend(diff_tables(ds_source.tables[qn], ds_target.tables[qn]))
        elif qn not in ds_source.tables:
            changes.append(TableAdded(table=ds_target.tables[qn]))
        else:
            changes.append(TableDropped(table=ds_source.tables[qn]))
    changes.extend(diff_objects(ds_source.views, ds_target.views))
    changes.extend(diff_objects(ds_source.procedures, ds_target.procedures))
    changes.extend(diff_objects(ds_source.functions, ds_target.functions))
    changes.extend(diff_indexes(ds_source.indexes, ds_target.indexes))

    for type_change in diff_types(list(ds_source.types.values()), list(ds_target.types.values())):
        if isinstance(type_change, TypeReplaced):
            dependents = _dependent_routines(
                type_change.before.schema, type_change.before.name, ds_source, ds_target
            )
            if dependents:
                changes.append(
                    TypeSwap(
                        before=type_change.before, after=type_change.after, dependents=dependents
                    )
                )
                continue
        changes.append(type_change)

    return changes


def diff_dirs_to_sql(source: Path, target: Path) -> str:
    """Load two description directories, compute changes, and return the SQL body.

    No header labels are included — body only (suitable for embedding in a migration
    file or piping to another tool).
    """
    ds_source = load_description_set(source)
    ds_target = load_description_set(target)
    return emit_sql(build_changes(ds_source, ds_target))
