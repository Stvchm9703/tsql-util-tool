"""Reusable pipeline for computing and emitting diff changes between two DescriptionSets."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from tsql_util.diff.index_diff import diff_indexes
from tsql_util.diff.loader import DescriptionSet, load_description_set
from tsql_util.diff.object_diff import diff_objects
from tsql_util.diff.sql_emitter import emit_sql
from tsql_util.diff.table_diff import TableAdded, TableDropped, diff_tables


def build_changes(ds_source: DescriptionSet, ds_target: DescriptionSet) -> list[Any]:
    """Compute all changes between *ds_source* and *ds_target*.

    Replicates the change-collection logic from the ``diff`` CLI command:
    per-table diff (with ``TableAdded``/``TableDropped`` for one-sided tables),
    then ``diff_objects`` over views, procedures, functions, then
    ``diff_indexes`` over indexes.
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
    return changes


def diff_dirs_to_sql(source: Path, target: Path) -> str:
    """Load two description directories, compute changes, and return the SQL body.

    No header labels are included — body only (suitable for embedding in a migration
    file or piping to another tool).
    """
    ds_source = load_description_set(source)
    ds_target = load_description_set(target)
    return emit_sql(build_changes(ds_source, ds_target))
