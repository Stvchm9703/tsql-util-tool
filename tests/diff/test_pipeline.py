"""Tests for tsql_util.diff.pipeline."""

from __future__ import annotations

from pathlib import Path

from tsql_util.diff.loader import DescriptionSet
from tsql_util.diff.pipeline import build_changes, diff_dirs_to_sql
from tsql_util.diff.table_diff import TableAdded, TableDropped
from tsql_util.diff.type_diff import TypeAdded, TypeDropped, TypeReplaced, TypeSwap
from tsql_util.schema import AliasTypeDescription, Column, ProcedureDescription, TableDescription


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


# ---------------------------------------------------------------------------
# build_changes — types
# ---------------------------------------------------------------------------


def test_build_changes_includes_type_added() -> None:
    """A type present only in target is reported as TypeAdded."""
    t = AliasTypeDescription(schema="dbo", name="Money2", base_type="DECIMAL(19,4)")
    ds_source = DescriptionSet()
    ds_target = DescriptionSet(types={t.qualified_name: t})

    changes = build_changes(ds_source, ds_target)

    assert len(changes) == 1
    assert isinstance(changes[0], TypeAdded)
    assert changes[0].obj is t


def test_build_changes_includes_type_dropped() -> None:
    """A type present only in source is reported as TypeDropped."""
    t = AliasTypeDescription(schema="dbo", name="Money2", base_type="DECIMAL(19,4)")
    ds_source = DescriptionSet(types={t.qualified_name: t})
    ds_target = DescriptionSet()

    changes = build_changes(ds_source, ds_target)

    assert len(changes) == 1
    assert isinstance(changes[0], TypeDropped)
    assert changes[0].obj is t


def test_build_changes_includes_type_replaced() -> None:
    """A type changed between source and target is reported as TypeReplaced."""
    before = AliasTypeDescription(schema="dbo", name="Money2", base_type="DECIMAL(19,4)")
    after = AliasTypeDescription(schema="dbo", name="Money2", base_type="DECIMAL(19,2)")
    ds_source = DescriptionSet(types={before.qualified_name: before})
    ds_target = DescriptionSet(types={after.qualified_name: after})

    changes = build_changes(ds_source, ds_target)

    assert len(changes) == 1
    assert isinstance(changes[0], TypeReplaced)
    assert changes[0].before is before
    assert changes[0].after is after


# ---------------------------------------------------------------------------
# build_changes — TypeSwap (5-step swap for dependent routines)
# ---------------------------------------------------------------------------


def test_type_replaced_with_dependents_becomes_swap() -> None:
    """A TypeReplaced whose type is referenced by a dependent routine becomes a TypeSwap."""
    before = AliasTypeDescription(schema="dbo", name="Money2", base_type="DECIMAL(19,4)")
    after = AliasTypeDescription(schema="dbo", name="Money2", base_type="DECIMAL(19,2)")
    proc = ProcedureDescription(
        schema="dbo",
        name="P1",
        body="CREATE PROCEDURE dbo.P1 @Amt dbo.Money2 AS SELECT 1",
    )
    ds_source = DescriptionSet(
        types={before.qualified_name: before},
        procedures={proc.qualified_name: proc},
    )
    ds_target = DescriptionSet(
        types={after.qualified_name: after},
        procedures={proc.qualified_name: proc},
    )

    changes = build_changes(ds_source, ds_target)

    assert len(changes) == 1
    assert isinstance(changes[0], TypeSwap)
    assert changes[0].before is before
    assert changes[0].after is after
    assert len(changes[0].dependents) == 1
    assert changes[0].dependents[0].qualified_name == "dbo.P1"


def test_type_replaced_without_dependents_stays_drop_create() -> None:
    """A TypeReplaced whose type has no dependent routines stays a plain TypeReplaced."""
    before = AliasTypeDescription(schema="dbo", name="Money2", base_type="DECIMAL(19,4)")
    after = AliasTypeDescription(schema="dbo", name="Money2", base_type="DECIMAL(19,2)")
    proc = ProcedureDescription(
        schema="dbo", name="Unrelated", body="CREATE PROCEDURE dbo.Unrelated AS SELECT 1"
    )
    ds_source = DescriptionSet(
        types={before.qualified_name: before},
        procedures={proc.qualified_name: proc},
    )
    ds_target = DescriptionSet(
        types={after.qualified_name: after},
        procedures={proc.qualified_name: proc},
    )

    changes = build_changes(ds_source, ds_target)

    assert len(changes) == 1
    assert isinstance(changes[0], TypeReplaced)
    assert changes[0].before is before
    assert changes[0].after is after
