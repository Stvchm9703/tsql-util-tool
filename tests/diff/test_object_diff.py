from tsql_util.diff.object_diff import ObjectAdded, ObjectDropped, ObjectReplaced, diff_objects
from tsql_util.schema import ViewDescription


def _view(name: str, body: str) -> ViewDescription:
    return ViewDescription(schema="dbo", name=name, body=body)


def test_added_object_detected():
    a = {}
    b = {"dbo.V1": _view("V1", "CREATE VIEW dbo.V1 AS SELECT 1 AS x")}
    changes = diff_objects(a, b)
    assert any(isinstance(c, ObjectAdded) for c in changes)


def test_dropped_object_detected():
    obj = _view("V1", "CREATE VIEW dbo.V1 AS SELECT 1 AS x")
    changes = diff_objects({"dbo.V1": obj}, {})
    assert any(isinstance(c, ObjectDropped) for c in changes)


def test_replaced_when_body_differs():
    a = {"dbo.V1": _view("V1", "CREATE VIEW dbo.V1 AS SELECT 1 AS x")}
    b = {"dbo.V1": _view("V1", "CREATE VIEW dbo.V1 AS SELECT 2 AS x")}
    changes = diff_objects(a, b)
    assert any(isinstance(c, ObjectReplaced) for c in changes)


def test_no_change_for_same_body():
    body = "CREATE VIEW dbo.V1 AS SELECT 1 AS x"
    a = {"dbo.V1": _view("V1", body)}
    b = {"dbo.V1": _view("V1", body)}
    assert diff_objects(a, b) == []


def test_whitespace_normalized_for_equality():
    a = {"dbo.V1": _view("V1", "CREATE  VIEW  dbo.V1  AS  SELECT 1 AS x")}
    b = {"dbo.V1": _view("V1", "CREATE VIEW dbo.V1 AS SELECT 1 AS x")}
    assert diff_objects(a, b) == []
