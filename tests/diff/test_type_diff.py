"""Tests for tsql_util.diff.type_diff."""

from __future__ import annotations

from tsql_util.diff.type_diff import TypeAdded, TypeDropped, TypeReplaced, diff_types
from tsql_util.schema import AliasTypeDescription, Column, TableTypeDescription


def _alias(schema: str = "dbo", name: str = "Money2", base_type: str = "DECIMAL(19,4)",
           nullable: bool = True) -> AliasTypeDescription:
    return AliasTypeDescription(schema=schema, name=name, base_type=base_type, nullable=nullable)


def _table_type(schema: str = "dbo", name: str = "IdList",
                 columns: list[Column] | None = None) -> TableTypeDescription:
    if columns is None:
        columns = [Column(name="Id", data_type="INT", nullable=False)]
    return TableTypeDescription(schema=schema, name=name, columns=columns)


# ---------------------------------------------------------------------------
# alias types
# ---------------------------------------------------------------------------


def test_alias_type_added():
    a = _alias()
    changes = diff_types([], [a])
    assert len(changes) == 1
    assert isinstance(changes[0], TypeAdded)
    assert changes[0].obj is a


def test_alias_type_dropped():
    a = _alias()
    changes = diff_types([a], [])
    assert len(changes) == 1
    assert isinstance(changes[0], TypeDropped)
    assert changes[0].obj is a


def test_alias_type_replaced_on_base_type_change():
    before = _alias(base_type="DECIMAL(19,4)")
    after = _alias(base_type="DECIMAL(19,2)")
    changes = diff_types([before], [after])
    assert len(changes) == 1
    assert isinstance(changes[0], TypeReplaced)
    assert changes[0].before is before
    assert changes[0].after is after


def test_alias_type_replaced_on_nullable_change():
    before = _alias(nullable=True)
    after = _alias(nullable=False)
    changes = diff_types([before], [after])
    assert len(changes) == 1
    assert isinstance(changes[0], TypeReplaced)


def test_alias_type_unchanged_no_diff():
    before = _alias()
    after = _alias()
    assert diff_types([before], [after]) == []


# ---------------------------------------------------------------------------
# table (TVP) types
# ---------------------------------------------------------------------------


def test_table_type_added():
    t = _table_type()
    changes = diff_types([], [t])
    assert len(changes) == 1
    assert isinstance(changes[0], TypeAdded)
    assert changes[0].obj is t


def test_table_type_dropped():
    t = _table_type()
    changes = diff_types([t], [])
    assert len(changes) == 1
    assert isinstance(changes[0], TypeDropped)
    assert changes[0].obj is t


def test_table_type_replaced_on_column_list_change():
    before = _table_type(columns=[Column(name="Id", data_type="INT", nullable=False)])
    after = _table_type(
        columns=[
            Column(name="Id", data_type="INT", nullable=False),
            Column(name="Name", data_type="NVARCHAR(50)", nullable=True),
        ]
    )
    changes = diff_types([before], [after])
    assert len(changes) == 1
    assert isinstance(changes[0], TypeReplaced)


def test_table_type_unchanged_no_diff():
    before = _table_type()
    after = _table_type()
    assert diff_types([before], [after]) == []


def test_kind_change_alias_to_table_is_replaced():
    before = _alias(name="Widget")
    after = _table_type(name="Widget")
    changes = diff_types([before], [after])
    assert len(changes) == 1
    assert isinstance(changes[0], TypeReplaced)
