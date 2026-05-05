import pytest

from tsql_util.parse.dependency import (
    DependencyCycleError,
    build_dependency_graph,
    topological_order,
)
from tsql_util.schema import (
    AliasTypeDescription,
    TableDescription,
    ViewDescription,
)


def test_topo_order_respects_table_to_table_fk():
    users = TableDescription(schema="dbo", name="Users")
    orders = TableDescription(schema="dbo", name="Orders", dependencies_references=["dbo.Users"])
    g = build_dependency_graph([users, orders])
    order = topological_order(g)
    assert order.index("dbo.Users") < order.index("dbo.Orders")


def test_topo_order_view_after_table():
    users = TableDescription(schema="dbo", name="Users")
    view = ViewDescription(
        schema="dbo", name="ActiveUsers", body="...", dependencies_references=["dbo.Users"]
    )
    g = build_dependency_graph([users, view])
    order = topological_order(g)
    assert order.index("dbo.Users") < order.index("dbo.ActiveUsers")


def test_topo_order_chained_table_view_proc():
    users = TableDescription(schema="dbo", name="Users")
    orders = TableDescription(schema="dbo", name="Orders", dependencies_references=["dbo.Users"])
    view = ViewDescription(
        schema="dbo", name="V", body="...", dependencies_references=["dbo.Orders"]
    )
    g = build_dependency_graph([users, orders, view])
    order = topological_order(g)
    assert order.index("dbo.Users") < order.index("dbo.Orders") < order.index("dbo.V")


def test_cycle_detected():
    a = TableDescription(schema="dbo", name="A", dependencies_references=["dbo.B"])
    b = TableDescription(schema="dbo", name="B", dependencies_references=["dbo.A"])
    g = build_dependency_graph([a, b])
    with pytest.raises(DependencyCycleError):
        topological_order(g)


def test_objects_without_dependencies_references_attr_are_handled():
    alias = AliasTypeDescription(schema="dbo", name="EmailType", base_type="NVARCHAR(255)")
    users = TableDescription(schema="dbo", name="Users")
    g = build_dependency_graph([alias, users])
    order = topological_order(g)
    assert "dbo.EmailType" in order
    assert "dbo.Users" in order


def test_unknown_dependency_reference_does_not_crash():
    orphan = TableDescription(schema="dbo", name="Child", dependencies_references=["dbo.Missing"])
    g = build_dependency_graph([orphan])
    order = topological_order(g)
    assert order.index("dbo.Missing") < order.index("dbo.Child")


def test_self_reference_ignored():
    weird = TableDescription(schema="dbo", name="X", dependencies_references=["dbo.X"])
    g = build_dependency_graph([weird])
    order = topological_order(g)
    assert order == ["dbo.X"]
