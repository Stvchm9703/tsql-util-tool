from tsql_util.diff.table_diff import ColumnAdded, ColumnAltered, ColumnDropped, diff_tables
from tsql_util.schema import Column, TableDescription


def _table(*cols: Column) -> TableDescription:
    return TableDescription(schema="dbo", name="Users", columns=list(cols))


def test_added_column_detected():
    a = _table(Column(name="Id", data_type="INT", nullable=False))
    b = _table(
        Column(name="Id", data_type="INT", nullable=False),
        Column(name="Email", data_type="NVARCHAR(255)", nullable=False),
    )
    changes = diff_tables(a, b)
    assert any(isinstance(c, ColumnAdded) and c.column.name == "Email" for c in changes)


def test_data_type_change_detected():
    a = _table(Column(name="Email", data_type="VARCHAR(50)", nullable=False))
    b = _table(Column(name="Email", data_type="NVARCHAR(255)", nullable=False))
    changes = diff_tables(a, b)
    assert any(
        isinstance(c, ColumnAltered) and c.before.data_type != c.after.data_type
        for c in changes
    )


def test_dropped_column_detected():
    a = _table(
        Column(name="Id", data_type="INT", nullable=False),
        Column(name="OldCol", data_type="INT", nullable=True),
    )
    b = _table(Column(name="Id", data_type="INT", nullable=False))
    changes = diff_tables(a, b)
    assert any(isinstance(c, ColumnDropped) and c.column.name == "OldCol" for c in changes)


def test_no_changes_for_identical_tables():
    a = _table(Column(name="Id", data_type="INT", nullable=False))
    changes = diff_tables(a, a)
    assert changes == []
