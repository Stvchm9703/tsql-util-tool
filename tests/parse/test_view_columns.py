"""Tests for the AST view-column resolver (design §5, §10)."""

import warnings

from tsql_util.parse.view_columns import (
    build_catalog,
    expand_views,
    resolve_view_columns,
)
from tsql_util.schema import (
    Column,
    SynonymDescription,
    TableDescription,
    ViewColumn,
    ViewDescription,
)


def _table(schema: str, name: str, cols: list[str]) -> TableDescription:
    return TableDescription(
        schema=schema,
        name=name,
        columns=[Column(name=c, data_type="INT") for c in cols],
        constraints=[],
    )


def _view(schema: str, name: str, body: str, deps: list[str] | None = None) -> ViewDescription:
    return ViewDescription(schema=schema, name=name, body=body, dependencies_references=deps or [])


def _resolve(view: ViewDescription, *objs) -> list[ViewColumn]:
    catalog = build_catalog([view, *objs])
    return resolve_view_columns(view, catalog)


# --------------------------------------------------------------------------- #
# Alias forms                                                                  #
# --------------------------------------------------------------------------- #


def test_alias_as_keyword():
    ipc = _table("dbo", "IpcDetail", ["Id", "OrderId"])
    v = _view("dbo", "V", "CREATE VIEW dbo.V AS SELECT ipc.OrderId FROM dbo.IpcDetail AS ipc")
    cols = _resolve(v, ipc)
    assert cols == [
        ViewColumn(
            name="OrderId",
            source_schema="dbo",
            source_object="IpcDetail",
            source_column="OrderId",
            source_kind="table",
        )
    ]


def test_alias_bare():
    ipc = _table("dbo", "IpcDetail", ["Id", "OrderId"])
    v = _view("dbo", "V", "CREATE VIEW dbo.V AS SELECT ipc.Id FROM dbo.IpcDetail ipc")
    cols = _resolve(v, ipc)
    assert cols[0].source_object == "IpcDetail"
    assert cols[0].source_kind == "table"
    assert cols[0].name == "Id"


def test_no_alias_uses_table_name():
    t = _table("dbo", "Foo", ["a", "b"])
    v = _view("dbo", "V", "CREATE VIEW dbo.V AS SELECT Foo.a FROM dbo.Foo")
    cols = _resolve(v, t)
    assert cols[0].source_object == "Foo"
    assert cols[0].source_column == "a"


def test_schema_qualified():
    t = _table("sales", "Order", ["Id", "Status"])
    v = _view("dbo", "V", "CREATE VIEW dbo.V AS SELECT o.Status FROM sales.[Order] AS o")
    cols = _resolve(v, t)
    assert cols[0].source_schema == "sales"
    assert cols[0].source_object == "Order"


# --------------------------------------------------------------------------- #
# Star expansion                                                              #
# --------------------------------------------------------------------------- #


def test_alias_star_expands_table_columns():
    ipc = _table("dbo", "IpcDetail", ["Id", "OrderId", "PartNo"])
    v = _view(
        "dbo",
        "IpcSummary",
        "CREATE VIEW dbo.IpcSummary AS SELECT ipc.* FROM dbo.IpcDetail AS ipc",
    )
    cols = _resolve(v, ipc)
    assert [c.name for c in cols] == ["Id", "OrderId", "PartNo"]
    assert all(c.source_object == "IpcDetail" and c.source_kind == "table" for c in cols)
    assert cols[1].source_column == "OrderId"


def test_view_of_view_star_expands_in_topo_order():
    base = _table("dbo", "Base", ["x", "y"])
    inner = _view(
        "dbo",
        "InnerV",
        "CREATE VIEW dbo.InnerV AS SELECT b.* FROM dbo.Base AS b",
        deps=["dbo.Base"],
    )
    outer = _view(
        "dbo",
        "OuterV",
        "CREATE VIEW dbo.OuterV AS SELECT v.* FROM dbo.InnerV AS v",
        deps=["dbo.InnerV"],
    )
    expand_views([base, inner, outer])
    assert [c.name for c in inner.columns] == ["x", "y"]
    # Outer resolved against the already-expanded InnerV view.
    assert [c.name for c in outer.columns] == ["x", "y"]
    assert all(c.source_object == "InnerV" and c.source_kind == "view" for c in outer.columns)


# --------------------------------------------------------------------------- #
# Synonyms                                                                    #
# --------------------------------------------------------------------------- #


def test_synonym_followed_to_base_table():
    base = _table("dbo", "RealTable", ["c1", "c2"])
    syn = SynonymDescription(schema="dbo", name="Syn", target_schema="dbo", target_name="RealTable")
    v = _view("dbo", "V", "CREATE VIEW dbo.V AS SELECT s.c1 FROM dbo.Syn AS s")
    cols = _resolve(v, base, syn)
    # Transparent: provenance records the BASE table, not the synonym.
    assert cols[0].source_object == "RealTable"
    assert cols[0].source_kind == "table"


def test_synonym_star_followed_to_base():
    base = _table("dbo", "RealTable", ["c1", "c2"])
    syn = SynonymDescription(schema="dbo", name="Syn", target_schema="dbo", target_name="RealTable")
    v = _view("dbo", "V", "CREATE VIEW dbo.V AS SELECT s.* FROM dbo.Syn AS s")
    cols = _resolve(v, base, syn)
    assert [c.name for c in cols] == ["c1", "c2"]
    assert all(c.source_object == "RealTable" for c in cols)


def test_synonym_unreachable_base_warns_and_name_only():
    syn = SynonymDescription(schema="dbo", name="Syn", target_schema="ext", target_name="Missing")
    v = _view("dbo", "V", "CREATE VIEW dbo.V AS SELECT s.Col FROM dbo.Syn AS s")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        cols = _resolve(v, syn)
    assert any("could not be back-traced" in str(w.message) for w in caught)
    assert cols[0].name == "Col"
    assert cols[0].source_kind == "synonym"
    assert cols[0].source_object == "Syn"


def test_synonym_star_unreachable_base_sentinel_and_warns():
    syn = SynonymDescription(schema="dbo", name="Syn", target_schema="ext", target_name="Missing")
    v = _view("dbo", "V", "CREATE VIEW dbo.V AS SELECT s.* FROM dbo.Syn AS s")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        cols = _resolve(v, syn)
    assert any(str(w.message) for w in caught)
    assert cols == [ViewColumn(name="s.*")]


# --------------------------------------------------------------------------- #
# Bare star                                                                   #
# --------------------------------------------------------------------------- #


def test_bare_star_single_source_expands():
    t = _table("dbo", "Foo", ["a", "b", "c"])
    v = _view("dbo", "V", "CREATE VIEW dbo.V AS SELECT * FROM dbo.Foo")
    cols = _resolve(v, t)
    assert [c.name for c in cols] == ["a", "b", "c"]
    assert all(c.source_object == "Foo" for c in cols)


def test_bare_star_over_join_is_sentinel():
    a = _table("dbo", "A", ["a1"])
    b = _table("dbo", "B", ["b1"])
    v = _view(
        "dbo",
        "V",
        "CREATE VIEW dbo.V AS SELECT * FROM dbo.A AS a JOIN dbo.B AS b ON a.a1 = b.b1",
    )
    cols = _resolve(v, a, b)
    assert cols == [ViewColumn(name="*")]


# --------------------------------------------------------------------------- #
# Computed / fallback / collisions                                           #
# --------------------------------------------------------------------------- #


def test_computed_column_has_empty_provenance():
    a = _table("dbo", "Allocation", ["Qty", "Spare"])
    v = _view(
        "dbo",
        "V",
        "CREATE VIEW dbo.V AS SELECT a.Qty + a.Spare AS TotalQty FROM dbo.Allocation AS a",
    )
    cols = _resolve(v, a)
    assert cols == [ViewColumn(name="TotalQty")]


def test_mixed_star_named_and_computed():
    ipc = _table("dbo", "IpcDetail", ["Id", "OrderId", "PartNo"])
    ordh = _table("dbo", "OrderHeader", ["Id", "Status"])
    alloc = _table("dbo", "Allocation", ["Qty", "Spare"])
    v = _view(
        "dbo",
        "IpcSummary",
        "CREATE VIEW dbo.IpcSummary AS "
        "SELECT ipc.*, ord.Status AS OrderStatus, a.Qty + a.Spare AS TotalQty "
        "FROM dbo.IpcDetail AS ipc "
        "JOIN dbo.OrderHeader ord ON ord.Id = ipc.OrderId "
        "JOIN dbo.Allocation a ON a.Id = ipc.Id",
    )
    cols = _resolve(v, ipc, ordh, alloc)
    names = [c.name for c in cols]
    assert names == ["Id", "OrderId", "PartNo", "OrderStatus", "TotalQty"]
    order_status = next(c for c in cols if c.name == "OrderStatus")
    assert order_status.source_object == "OrderHeader"
    assert order_status.source_column == "Status"
    total = next(c for c in cols if c.name == "TotalQty")
    assert total.source_kind == ""


def test_unparseable_body_falls_back_to_name_only():
    # A body sqlglot cannot turn into a Select still yields name-only columns.
    v = _view(
        "dbo",
        "V",
        "CREATE VIEW dbo.V AS SELECT a, b FROM dbo.T PIVOT (SUM(x) FOR y IN ([1])) p",
    )
    cols = resolve_view_columns(v, build_catalog([v]))
    assert all(isinstance(c, ViewColumn) for c in cols)
    assert all(c.source_kind == "" for c in cols)
    assert [c.name for c in cols] == ["a", "b"]


def test_cross_schema_collision_prefers_exact_match():
    sales_order = _table("sales", "Order", ["sx"])
    dbo_order = _table("dbo", "Order", ["dx"])
    v = _view("dbo", "V", "CREATE VIEW dbo.V AS SELECT o.sx FROM sales.[Order] AS o")
    cols = _resolve(v, sales_order, dbo_order)
    assert cols[0].source_schema == "sales"
    assert cols[0].source_object == "Order"


def test_expand_views_mutates_in_place():
    ipc = _table("dbo", "IpcDetail", ["Id", "OrderId"])
    v = _view(
        "dbo",
        "IpcSummary",
        "CREATE VIEW dbo.IpcSummary AS SELECT ipc.* FROM dbo.IpcDetail AS ipc",
        deps=["dbo.IpcDetail"],
    )
    expand_views([ipc, v])
    assert [c.name for c in v.columns] == ["Id", "OrderId"]
    assert v.columns[0].source_kind == "table"
