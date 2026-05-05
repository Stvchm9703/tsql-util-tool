from tsql_util.schema import (
    AliasTypeDescription,
    Column,
    Constraint,
    ConstraintType,
    DatabaseMeta,
    ForeignKeyRef,
    FunctionDescription,
    Identifier,
    Identity,
    IndexColumn,
    IndexDescription,
    Parameter,
    ProcedureDescription,
    SynonymDescription,
    TableDescription,
    TableTypeDescription,
    ToolMeta,
    ViewDescription,
)


def test_identifier_qualified():
    i = Identifier(schema="dbo", name="Users")
    assert i.qualified == "dbo.Users"


def test_table_description_equality_and_qualified_name():
    col = Column(
        name="Id",
        data_type="INT",
        nullable=False,
        identity=Identity(seed=1, increment=1),
    )
    constraint = Constraint(
        type=ConstraintType.PRIMARY_KEY,
        name="PK_Users",
        columns=["Id"],
        clustered=True,
    )
    t1 = TableDescription(
        schema="dbo",
        name="Users",
        columns=[col],
        constraints=[constraint],
    )
    t2 = TableDescription(
        schema="dbo",
        name="Users",
        columns=[col],
        constraints=[constraint],
    )
    assert t1 == t2
    assert t1.qualified_name == "dbo.Users"
    assert t1.dependencies_references == []


def test_foreign_key_constraint():
    c = Constraint(
        type=ConstraintType.FOREIGN_KEY,
        name="FK_Users_Org",
        columns=["OrgId"],
        fk=ForeignKeyRef(
            ref_schema="dbo",
            ref_table="Organizations",
            ref_columns=["Id"],
            on_delete="NO ACTION",
            on_update="NO ACTION",
        ),
    )
    assert c.fk is not None
    assert c.fk.ref_table == "Organizations"
    assert c.fk.on_delete == "NO ACTION"


def test_constraint_type_values():
    assert ConstraintType.PRIMARY_KEY.value == "primary_key"
    assert ConstraintType.UNIQUE.value == "unique"
    assert ConstraintType.FOREIGN_KEY.value == "foreign_key"
    assert ConstraintType.CHECK.value == "check"
    assert ConstraintType.DEFAULT.value == "default"


def test_view_preserves_body():
    v = ViewDescription(
        schema="dbo",
        name="ActiveUsers",
        body="CREATE VIEW dbo.ActiveUsers AS SELECT 1",
        dependencies_references=["dbo.Users"],
    )
    assert v.qualified_name == "dbo.ActiveUsers"
    assert "CREATE VIEW" in v.body


def test_procedure_with_parameters():
    p = ProcedureDescription(
        schema="dbo",
        name="GetUser",
        parameters=[Parameter(name="@id", data_type="INT", direction="in")],
        body="CREATE PROCEDURE ...",
        dependencies_references=["dbo.Users"],
    )
    assert p.parameters[0].name == "@id"
    assert p.parameters[0].direction == "in"
    assert p.qualified_name == "dbo.GetUser"


def test_function_with_parameters():
    f = FunctionDescription(
        schema="dbo",
        name="FullName",
        parameters=[
            Parameter(name="@first", data_type="NVARCHAR(50)", direction="in"),
            Parameter(name="@last", data_type="NVARCHAR(50)", direction="in"),
        ],
        body="CREATE FUNCTION ...",
    )
    assert len(f.parameters) == 2
    assert f.qualified_name == "dbo.FullName"


def test_alias_type():
    a = AliasTypeDescription(
        schema="dbo", name="EmailType", base_type="NVARCHAR(255)", nullable=False
    )
    assert a.kind == "alias"
    assert a.qualified_name == "dbo.EmailType"


def test_table_type_tvp():
    t = TableTypeDescription(
        schema="dbo",
        name="tvp_X",
        columns=[
            Column(name="Id", data_type="INT", nullable=False),
            Column(name="Note", data_type="NVARCHAR(MAX)", nullable=True),
        ],
    )
    assert t.kind == "table"
    assert t.qualified_name == "dbo.tvp_X"
    assert [c.name for c in t.columns] == ["Id", "Note"]


def test_alias_and_table_type_are_distinct_classes():
    a = AliasTypeDescription(schema="dbo", name="X", base_type="INT")
    t = TableTypeDescription(schema="dbo", name="Y")
    assert a.kind != t.kind
    assert type(a) is not type(t)


def test_synonym():
    s = SynonymDescription(
        schema="dbo",
        name="UsersSyn",
        target_schema="dbo",
        target_name="Users",
        dependencies_references=["dbo.Users"],
    )
    assert s.qualified_name == "dbo.UsersSyn"


def test_index():
    idx = IndexDescription(
        schema="dbo",
        table="Users",
        name="IX_Users_Email",
        unique=True,
        clustered=False,
        columns=[IndexColumn(name="Email", direction="ASC")],
        include=["IsActive"],
        filter="Email IS NOT NULL",
        dependencies_references=["dbo.Users"],
    )
    assert idx.unique is True
    assert idx.columns[0].direction == "ASC"
    assert idx.include == ["IsActive"]


def test_meta():
    m = DatabaseMeta(
        name="MyDb",
        collation="SQL_Latin1_General_CP1_CI_AS",
        compatibility_level=140,
        tool=ToolMeta(
            schema_version=1,
            backup_time="2026-05-03T10:00:00Z",
            source="parse",
            sqlglot_version="25.0.0",
        ),
    )
    assert m.tool is not None
    assert m.tool.schema_version == 1
    assert m.tool.source == "parse"
