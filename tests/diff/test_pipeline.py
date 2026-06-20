"""Tests for tsql_util.diff.pipeline."""

from __future__ import annotations

from pathlib import Path

from tsql_util.diff.loader import DescriptionSet
from tsql_util.diff.pipeline import build_changes, diff_dirs_to_sql
from tsql_util.diff.table_diff import TableAdded, TableDropped
from tsql_util.schema import Column, TableDescription


def _make_table(schema: str = "dbo", name: str = "Users") -> TableDescription:
    return TableDescription(
        schema=schema,
        name=name,
        columns=[Column(name="Id", data_type="INT", nullable=False)],
        constraints=[],
    )


# ---------------------------------------------------------------------------
# diff_dirs_to_sql
# ---------------------------------------------------------------------------


def test_diff_dirs_to_sql_empty_dirs(tmp_path: Path) -> None:
    """Two empty description directories produce no changes → empty string."""
    source = tmp_path / "source"
    target = tmp_path / "target"
    source.mkdir()
    target.mkdir()
    assert diff_dirs_to_sql(source, target) == ""


# ---------------------------------------------------------------------------
# build_changes — TableAdded / TableDropped
# ---------------------------------------------------------------------------


def test_build_changes_table_added() -> None:
    """A table present only in target is reported as TableAdded."""
    table = _make_table()
    qn = table.qualified_name
    ds_source = DescriptionSet()
    ds_target = DescriptionSet(tables={qn: table})

    changes = build_changes(ds_source, ds_target)

    assert len(changes) == 1
    assert isinstance(changes[0], TableAdded)
    assert changes[0].table is table


def test_build_changes_table_dropped() -> None:
    """A table present only in source is reported as TableDropped."""
    table = _make_table()
    qn = table.qualified_name
    ds_source = DescriptionSet(tables={qn: table})
    ds_target = DescriptionSet()

    changes = build_changes(ds_source, ds_target)

    assert len(changes) == 1
    assert isinstance(changes[0], TableDropped)
    assert changes[0].table is table
