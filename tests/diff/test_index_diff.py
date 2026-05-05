from tsql_util.diff.index_diff import IndexAdded, IndexDropped, IndexReplaced, diff_indexes
from tsql_util.schema import IndexColumn, IndexDescription


def _idx(name: str, cols=("Id",)) -> IndexDescription:
    return IndexDescription(
        schema="dbo",
        table="Users",
        name=name,
        unique=False,
        clustered=False,
        columns=[IndexColumn(name=c, direction="ASC") for c in cols],
    )


def test_added_index():
    changes = diff_indexes({}, {"dbo.Users.IX_1": _idx("IX_1")})
    assert any(isinstance(c, IndexAdded) for c in changes)


def test_dropped_index():
    idx = _idx("IX_1")
    changes = diff_indexes({"dbo.Users.IX_1": idx}, {})
    assert any(isinstance(c, IndexDropped) for c in changes)


def test_replaced_on_column_change():
    a = {"dbo.Users.IX_1": _idx("IX_1", cols=("Id",))}
    b = {"dbo.Users.IX_1": _idx("IX_1", cols=("Email",))}
    changes = diff_indexes(a, b)
    assert any(isinstance(c, IndexReplaced) for c in changes)


def test_no_change_for_identical():
    idx = _idx("IX_1")
    assert diff_indexes({"dbo.Users.IX_1": idx}, {"dbo.Users.IX_1": idx}) == []
