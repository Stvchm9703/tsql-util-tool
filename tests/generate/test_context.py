from tsql_util.diff.loader import DescriptionSet
from tsql_util.generate.context import build_context
from tsql_util.schema import (
    AliasTypeDescription,
    Column,
    Constraint,
    ConstraintType,
    ForeignKeyRef,
    FunctionDescription,
    Identity,
    IndexColumn,
    IndexDescription,
    Parameter,
    ProcedureDescription,
    SynonymDescription,
    TableDescription,
    TableTypeDescription,
    ViewColumn,
    ViewDescription,
)


def _simple_ds() -> DescriptionSet:
    ds = DescriptionSet()
    ds.tables["dbo.Users"] = TableDescription(
        schema="dbo",
        name="Users",
        columns=[
            Column(
                name="Id",
                data_type="INT",
                nullable=False,
                identity=Identity(seed=1, increment=1),
            ),
            Column(name="Email", data_type="NVARCHAR(255)", nullable=True, default="NULL"),
            Column(name="Age", data_type="INT", nullable=True, check="Age > 0"),
        ],
        constraints=[
            Constraint(
                type=ConstraintType.PRIMARY_KEY, name="PK_Users", columns=["Id"], clustered=True
            ),
            Constraint(
                type=ConstraintType.FOREIGN_KEY,
                name="FK_Users_Roles",
                columns=["RoleId"],
                fk=ForeignKeyRef(
                    ref_schema="dbo",
                    ref_table="Roles",
                    ref_columns=["Id"],
                    on_delete="NO ACTION",
                    on_update="NO ACTION",
                ),
            ),
            Constraint(
                type=ConstraintType.CHECK,
                name="CK_Age",
                columns=[],
                expression="Age > 0",
            ),
        ],
    )
    ds.views["dbo.ActiveUsers"] = ViewDescription(
        schema="dbo",
        name="ActiveUsers",
        body="CREATE VIEW dbo.ActiveUsers AS SELECT Id FROM dbo.Users",
        columns=[
            ViewColumn(
                name="Id",
                source_schema="dbo",
                source_object="Users",
                source_column="Id",
                source_kind="table",
            )
        ],
    )
    ds.procedures["dbo.GetUser"] = ProcedureDescription(
        schema="dbo",
        name="GetUser",
        body="CREATE PROCEDURE dbo.GetUser @id INT AS SELECT * FROM dbo.Users WHERE Id = @id;",
        parameters=[Parameter(name="@id", data_type="INT", direction="in")],
    )
    ds.functions["dbo.FullName"] = FunctionDescription(
        schema="dbo",
        name="FullName",
        body="CREATE FUNCTION dbo.FullName(@f NVARCHAR(50)) RETURNS NVARCHAR(50) AS BEGIN RETURN @f; END",
        parameters=[Parameter(name="@f", data_type="NVARCHAR(50)")],
        return_type="NVARCHAR(50)",
    )
    ds.indexes["dbo.Users.IX_Email"] = IndexDescription(
        schema="dbo",
        table="Users",
        name="IX_Email",
        unique=True,
        clustered=False,
        columns=[IndexColumn(name="Email", direction="ASC")],
        include=["Id"],
        filter="Email IS NOT NULL",
    )
    ds.synonyms["dbo.OldUsers"] = SynonymDescription(
        schema="dbo", name="OldUsers", target_schema="archive", target_name="Users"
    )
    ds.types["dbo.PhoneNumber"] = AliasTypeDescription(
        schema="dbo", name="PhoneNumber", base_type="NVARCHAR(20)", nullable=True, kind="alias"
    )
    ds.types["dbo.IdList"] = TableTypeDescription(
        schema="dbo",
        name="IdList",
        columns=[Column(name="Id", data_type="INT", nullable=False)],
        kind="table",
    )
    return ds


def test_build_context_has_expected_keys():
    ctx = build_context(_simple_ds())
    for key in ("meta", "tables", "views", "procedures", "functions", "indexes", "synonyms", "types"):
        assert key in ctx


def test_tables_contain_columns():
    ctx = build_context(_simple_ds())
    assert len(ctx["tables"]) == 1
    t = ctx["tables"][0]
    assert t["name"] == "Users"
    assert len(t["columns"]) == 3
    assert t["columns"][0]["name"] == "Id"


def test_views_contain_columns_and_body():
    ctx = build_context(_simple_ds())
    assert len(ctx["views"]) == 1
    v = ctx["views"][0]
    assert v["name"] == "ActiveUsers"
    assert v["columns"] == [
        {
            "name": "Id",
            "source_schema": "dbo",
            "source_object": "Users",
            "source_column": "Id",
            "source_kind": "table",
        }
    ]
    assert "SELECT" in v["body"].upper()


def test_procedures_and_functions_in_context():
    ctx = build_context(_simple_ds())
    assert len(ctx["procedures"]) == 1
    assert ctx["procedures"][0]["name"] == "GetUser"
    assert len(ctx["functions"]) == 1
    assert ctx["functions"][0]["return_type"] == "NVARCHAR(50)"


def test_indexes_synonyms_types_in_context():
    ctx = build_context(_simple_ds())
    assert len(ctx["indexes"]) == 1
    idx = ctx["indexes"][0]
    assert idx["unique"] is True
    assert idx["include"] == ["Id"]
    assert idx["filter"] == "Email IS NOT NULL"

    assert len(ctx["synonyms"]) == 1
    assert ctx["synonyms"][0]["target_name"] == "Users"

    assert len(ctx["types"]) == 2
    alias = next(t for t in ctx["types"] if t["kind"] == "alias")
    assert alias["base_type"] == "NVARCHAR(20)"
    tbl_type = next(t for t in ctx["types"] if t["kind"] == "table")
    assert len(tbl_type["columns"]) == 1


def test_constraint_fk_fields_in_context():
    ctx = build_context(_simple_ds())
    t = ctx["tables"][0]
    fk = next(c for c in t["constraints"] if c["type"] == "foreign_key")
    assert fk["ref_table"] == "Roles"
    assert fk["on_delete"] == "NO ACTION"


def test_column_identity_and_check_in_context():
    ctx = build_context(_simple_ds())
    t = ctx["tables"][0]
    id_col = next(c for c in t["columns"] if c["name"] == "Id")
    assert id_col["identity"] == {"seed": 1, "increment": 1}
    age_col = next(c for c in t["columns"] if c["name"] == "Age")
    assert age_col["check"] == "Age > 0"
