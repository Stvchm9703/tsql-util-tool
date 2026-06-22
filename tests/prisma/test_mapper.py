"""Tests for build_prisma_schema mapping rules (spec §7–§10)."""

from tsql_util.prisma.mapper import build_prisma_schema
from tsql_util.schema.base import (
    Column,
    Constraint,
    ConstraintType,
    ForeignKeyRef,
    Identity,
)
from tsql_util.schema.index import IndexColumn, IndexDescription
from tsql_util.schema.table import TableDescription
from tsql_util.schema.type_ import TableTypeDescription
from tsql_util.schema.view import ViewColumn, ViewDescription


def _field(model, name):
    for f in model.fields:
        if f.name == name:
            return f
    raise KeyError(name)


def _users_table():
    return TableDescription(
        schema="dbo",
        name="Users",
        columns=[
            Column(name="Id", data_type="int", nullable=False, identity=Identity()),
            Column(name="Email", data_type="nvarchar(255)", nullable=False),
            Column(name="CreatedOn", data_type="datetime2", nullable=False,
                   default="getdate()"),
        ],
        constraints=[
            Constraint(type=ConstraintType.PRIMARY_KEY, name="PK_Users", columns=["Id"]),
            Constraint(type=ConstraintType.UNIQUE, name="UQ_Email", columns=["Email"]),
        ],
        dependencies_references=[],
    )


def test_single_pk_and_identity():
    schema = build_prisma_schema([_users_table()], [], [], [])
    model = schema.models[0]
    idf = _field(model, "Id")
    assert "@id" in idf.attrs
    assert "@default(autoincrement())" in idf.attrs
    assert idf.optional is False  # PK forced non-optional


def test_single_unique_on_field():
    schema = build_prisma_schema([_users_table()], [], [], [])
    model = schema.models[0]
    assert "@unique" in _field(model, "Email").attrs
    # No block-level @@unique for a single column.
    assert not any(a.startswith("@@unique") for a in model.block_attrs)


def test_native_attr_and_now_default():
    schema = build_prisma_schema([_users_table()], [], [], [])
    model = schema.models[0]
    assert "@db.NVarChar(255)" in _field(model, "Email").attrs
    assert "@default(now())" in _field(model, "CreatedOn").attrs


def test_composite_pk_block_attr():
    table = TableDescription(
        schema="dbo",
        name="OrderItem",
        columns=[
            Column(name="OrderId", data_type="int", nullable=False),
            Column(name="LineNo", data_type="int", nullable=False),
        ],
        constraints=[
            Constraint(type=ConstraintType.PRIMARY_KEY, name="PK",
                       columns=["OrderId", "LineNo"]),
        ],
        dependencies_references=[],
    )
    model = build_prisma_schema([table], [], [], []).models[0]
    assert "@@id([OrderId, LineNo])" in model.block_attrs
    # Composite PK columns are forced non-optional.
    assert _field(model, "OrderId").optional is False
    assert _field(model, "LineNo").optional is False


def test_unique_constraint_and_unique_index_dedup():
    table = TableDescription(
        schema="dbo",
        name="Acct",
        columns=[Column(name="Code", data_type="varchar(10)", nullable=False)],
        constraints=[
            Constraint(type=ConstraintType.UNIQUE, name="UQ", columns=["Code"]),
        ],
        dependencies_references=[],
    )
    idx = IndexDescription(
        schema="dbo", table="Acct", name="IX_Code", unique=True,
        columns=[IndexColumn(name="Code")],
    )
    model = build_prisma_schema([table], [], [], [idx]).models[0]
    # Single @unique on the field, exactly once, and no @@unique block dup.
    assert _field(model, "Code").attrs.count("@unique") == 1
    assert not any(a.startswith("@@unique") for a in model.block_attrs)


def test_composite_unique_block_attr():
    table = TableDescription(
        schema="dbo",
        name="Pair",
        columns=[
            Column(name="A", data_type="int", nullable=False),
            Column(name="B", data_type="int", nullable=False),
        ],
        constraints=[
            Constraint(type=ConstraintType.UNIQUE, name="UQ_AB", columns=["A", "B"]),
        ],
        dependencies_references=[],
    )
    model = build_prisma_schema([table], [], [], []).models[0]
    assert "@@unique([A, B])" in model.block_attrs


def test_non_unique_index_block_attr():
    table = TableDescription(
        schema="dbo",
        name="T",
        columns=[Column(name="X", data_type="int")],
        constraints=[],
        dependencies_references=[],
    )
    idx = IndexDescription(
        schema="dbo", table="T", name="IX_X", unique=False,
        columns=[IndexColumn(name="X")],
    )
    model = build_prisma_schema([table], [], [], [idx]).models[0]
    assert "@@index([X])" in model.block_attrs


def test_default_variants():
    table = TableDescription(
        schema="dbo",
        name="Defaults",
        columns=[
            Column(name="Count", data_type="int", default="((0))"),
            Column(name="Active", data_type="bit", default="(1)"),
            Column(name="Disabled", data_type="bit", default="(0)"),
            Column(name="Label", data_type="varchar(50)", default="('hi')"),
            Column(name="Gen", data_type="int", default="(next value for seq)"),
        ],
        constraints=[],
        dependencies_references=[],
    )
    model = build_prisma_schema([table], [], [], []).models[0]
    assert "@default(0)" in _field(model, "Count").attrs
    assert "@default(true)" in _field(model, "Active").attrs
    assert "@default(false)" in _field(model, "Disabled").attrs
    assert '@default("hi")' in _field(model, "Label").attrs
    assert '@default(dbgenerated("next value for seq"))' in _field(model, "Gen").attrs


def test_computed_column_doc_and_no_default():
    table = TableDescription(
        schema="dbo",
        name="C",
        columns=[
            Column(name="Total", data_type="int", computed="Qty * Price",
                   default="(0)"),
        ],
        constraints=[],
        dependencies_references=[],
    )
    model = build_prisma_schema([table], [], [], []).models[0]
    f = _field(model, "Total")
    assert f.doc is not None and "computed: Qty * Price" in f.doc
    assert not any(a.startswith("@default") for a in f.attrs)


def test_fk_doc_comment():
    table = TableDescription(
        schema="dbo",
        name="Orders",
        columns=[Column(name="UserId", data_type="int", nullable=False)],
        constraints=[
            Constraint(
                type=ConstraintType.FOREIGN_KEY,
                name="FK_Orders_Users",
                columns=["UserId"],
                fk=ForeignKeyRef(ref_schema="dbo", ref_table="Users",
                                 ref_columns=["Id"]),
            ),
        ],
        dependencies_references=[],
    )
    model = build_prisma_schema([table], [], [], []).models[0]
    f = _field(model, "UserId")
    assert f.doc is not None and "FK -> dbo.Users(Id)" in f.doc
    # Scalar FK, no @relation.
    assert not any("@relation" in a for a in f.attrs)


def test_name_sanitization_sets_db_name():
    table = TableDescription(
        schema="dbo",
        name="Order Details",  # space -> invalid identifier
        columns=[Column(name="2Cool", data_type="int")],  # leading digit
        constraints=[],
        dependencies_references=[],
    )
    model = build_prisma_schema([table], [], [], []).models[0]
    assert model.name == "Order_Details"
    assert model.db_name == "Order Details"
    f = model.fields[0]
    assert f.name == "_2Cool"
    assert f.db_name == "2Cool"


def test_valid_names_have_no_db_name():
    model = build_prisma_schema([_users_table()], [], [], []).models[0]
    assert model.db_name is None
    assert all(f.db_name is None for f in model.fields)


def test_schema_attr_on_every_block():
    table = _users_table()
    view = ViewDescription(schema="sales", name="V", body="x",
                           columns=[ViewColumn(name="a")],
                           dependencies_references=[])
    tt = TableTypeDescription(schema="dbo", name="TVP",
                              columns=[Column(name="c", data_type="int")], kind="table")
    schema = build_prisma_schema([table], [view], [tt], [])
    for m in schema.models:
        assert any(a == f'@@schema("{m.schema}")' for a in m.block_attrs)
    for v in schema.views:
        assert any(a == f'@@schema("{v.schema}")' for a in v.block_attrs)


def test_schemas_aggregation_sorted_unique():
    t1 = TableDescription(schema="sales", name="A", columns=[], constraints=[],
                          dependencies_references=[])
    t2 = TableDescription(schema="dbo", name="B", columns=[], constraints=[],
                          dependencies_references=[])
    schema = build_prisma_schema([t1, t2], [], [], [])
    assert schema.schemas == ["dbo", "sales"]
    assert schema.datasource["schemas"] == ["dbo", "sales"]


def test_view_placeholder_fields_and_emit_views():
    view = ViewDescription(schema="dbo", name="ActiveUsers", body="...",
                           columns=[ViewColumn(name="Id"), ViewColumn(name="Email")],
                           dependencies_references=[])
    schema = build_prisma_schema([], [view], [], [])
    assert schema.emit_views is True
    assert "views" in schema.generator["previewFeatures"]
    vm = schema.views[0]
    assert vm.is_view is True
    for f in vm.fields:
        assert f.type == "String"
        assert f.optional is True
        assert f.doc == "TODO: verify type"
    assert vm.doc is not None and "name-only placeholders" in vm.doc


def test_no_views_means_no_views_feature():
    schema = build_prisma_schema([_users_table()], [], [], [])
    assert schema.emit_views is False
    assert "views" not in schema.generator["previewFeatures"]
    assert "multiSchema" in schema.generator["previewFeatures"]


def test_table_type_model():
    tt = TableTypeDescription(
        schema="dbo", name="tvp_Cash",
        columns=[Column(name="DeviceId", data_type="int"),
                 Column(name="Amount", data_type="decimal(18,2)")],
        kind="table",
    )
    schema = build_prisma_schema([], [], [tt], [])
    model = schema.models[0]
    assert model.is_view is False
    assert model.doc == "table type (informational; not a real table)"
    assert _field(model, "Amount").attrs == ["@db.Decimal(18,2)"]


def test_unknown_type_todo_doc():
    table = TableDescription(
        schema="dbo", name="G",
        columns=[Column(name="Loc", data_type="geography")],
        constraints=[], dependencies_references=[],
    )
    model = build_prisma_schema([table], [], [], []).models[0]
    f = _field(model, "Loc")
    assert f.type == "String"
    assert f.doc is not None and "TODO: unmapped type geography" in f.doc
