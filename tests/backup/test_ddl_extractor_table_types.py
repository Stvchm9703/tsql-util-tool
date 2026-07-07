"""Fake-cursor unit test for extract_table_types (extractors are otherwise untested)."""

from __future__ import annotations

from tsql_util.backup.ddl_extractor import extract_table_types
from tsql_util.schema import TableTypeDescription


class _FakeCursor:
    def __init__(self, table_types_rows, columns_rows):
        self._table_types_rows = table_types_rows
        self._columns_rows = columns_rows
        self._result: list = []

    def execute(self, sql, *params):
        sql_upper = sql.upper()
        if "SYS.TABLE_TYPES" in sql_upper:
            self._result = self._table_types_rows
        elif "SYS.COLUMNS" in sql_upper:
            obj_id = params[0]
            self._result = self._columns_rows.get(obj_id, [])
        else:
            self._result = []
        return self

    def fetchall(self):
        return self._result


class _FakeConn:
    def __init__(self, table_types_rows, columns_rows):
        self._cursor = _FakeCursor(table_types_rows, columns_rows)

    def cursor(self):
        return self._cursor


def test_extract_table_types_returns_description_with_columns():
    table_types_rows = [("dbo", "MyTvp", 101)]
    columns_rows = {
        101: [
            ("Id", "int", 4, 10, 0, False, False, None, None, None, None),
            ("Name", "nvarchar", 100, 0, 0, True, False, None, None, None, None),
        ]
    }
    conn = _FakeConn(table_types_rows, columns_rows)

    result = extract_table_types(conn)

    assert len(result) == 1
    t = result[0]
    assert isinstance(t, TableTypeDescription)
    assert t.schema == "dbo"
    assert t.name == "MyTvp"
    assert t.kind == "table"
    assert [c.name for c in t.columns] == ["Id", "Name"]
    assert t.columns[0].data_type == "int"
    assert t.columns[0].nullable is False
    assert t.columns[1].data_type == "NVARCHAR(50)"
    assert t.columns[1].nullable is True


def test_extract_table_types_empty_when_no_user_defined_types():
    conn = _FakeConn([], {})

    result = extract_table_types(conn)

    assert result == []
