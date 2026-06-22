from pathlib import Path

from tsql_util.describe.reader import (
    read_function,
    read_index,
    read_meta,
    read_procedure,
    read_synonym,
    read_table,
    read_type,
    read_view,
)
from tsql_util.describe.writer import (
    write_alias_type,
    write_function,
    write_index,
    write_meta,
    write_procedure,
    write_synonym,
    write_table,
    write_table_type,
    write_view,
)
from tsql_util.schema import (
    AliasTypeDescription,
    Column,
    Constraint,
    ConstraintType,
    DatabaseMeta,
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
    ToolMeta,
    ViewColumn,
    ViewDescription,
)

PARSED_AT = "2026-05-03T10:00:00Z"


def test_meta_round_trip(tmp_path: Path):
    m = DatabaseMeta(
        name="MyDb",
        collation="SQL_Latin1_General_CP1_CI_AS",
        compatibility_level=140,
        tool=ToolMeta(
            schema_version=1, backup_time=PARSED_AT, source="parse", sqlglot_version="25.0.0"
        ),
    )
    write_meta(m, tmp_path)
    back = read_meta(tmp_path / "meta.toml")
    # NOTE: write_meta sets `Generated:` comment to wall-clock time. The dataclass
    # values themselves are stable. Equality should hold.
    assert back == m


def test_table_round_trip_full_shape(tmp_path: Path):
    t = TableDescription(
        schema="dbo",
        name="Users",
        columns=[
            Column(
                name="Id", data_type="INT", nullable=False, identity=Identity(seed=1, increment=1)
            ),
            Column(name="Email", data_type="NVARCHAR(255)", nullable=False, default="''"),
            Column(name="Score", data_type="INT", nullable=True, computed="Email + 1"),
        ],
        constraints=[
            Constraint(
                type=ConstraintType.PRIMARY_KEY, name="PK_Users", columns=["Id"], clustered=True
            ),
            Constraint(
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
            ),
            Constraint(type=ConstraintType.UNIQUE, name="UQ_Users_Email", columns=["Email"]),
        ],
        dependencies_references=["dbo.Organizations"],
    )
    out = write_table(t, tmp_path, source_path=Path("Users.sql"), parsed_at=PARSED_AT)
    back = read_table(out)
    assert back == t


def test_view_round_trip(tmp_path: Path):
    v = ViewDescription(
        schema="dbo",
        name="ActiveUsers",
        body="CREATE VIEW dbo.ActiveUsers AS\nSELECT 1 AS x",
        dependencies_references=["dbo.Users"],
    )
    out = write_view(v, tmp_path, source_path=Path("a.sql"), parsed_at=PARSED_AT)
    assert read_view(out) == v


def test_view_round_trip_with_provenance(tmp_path: Path):
    v = ViewDescription(
        schema="dbo",
        name="IpcSummary",
        body="CREATE VIEW dbo.IpcSummary AS\nSELECT Id, X + Y AS TotalQty FROM dbo.IpcDetail",
        columns=[
            ViewColumn(
                name="Id",
                source_schema="dbo",
                source_object="IpcDetail",
                source_column="Id",
                source_kind="table",
            ),
            ViewColumn(name="TotalQty"),  # computed — empty provenance
        ],
        dependencies_references=["dbo.IpcDetail"],
    )
    out = write_view(v, tmp_path, source_path=Path("ipc.sql"), parsed_at=PARSED_AT)
    assert read_view(out) == v


def test_view_round_trip_legacy_string_columns(tmp_path: Path):
    """A legacy `columns = ["a", "b"]` list is read back as name-only ViewColumns."""
    import tomllib

    out = write_view(
        ViewDescription(schema="dbo", name="Legacy", body="CREATE VIEW dbo.Legacy AS SELECT a, b"),
        tmp_path,
        source_path=Path("l.sql"),
        parsed_at=PARSED_AT,
    )
    # Rewrite the file with the legacy bare-string column shape.
    text = out.read_text(encoding="utf-8")
    body_line = next(line for line in text.splitlines() if line.startswith("body ="))
    out.write_text(
        '[view]\nschema = "dbo"\nname = "Legacy"\ncolumns = ["a", "a.*", "b"]\n'
        + body_line
        + '\n\n[dependencies]\nreferences = []\n',
        encoding="utf-8",
    )
    # Sanity: the rewritten file is valid TOML with a list-of-strings columns value.
    assert tomllib.loads(out.read_text(encoding="utf-8"))["view"]["columns"] == ["a", "a.*", "b"]

    back = read_view(out)
    assert back.columns == [
        ViewColumn(name="a"),
        ViewColumn(name="a.*"),
        ViewColumn(name="b"),
    ]


def test_procedure_round_trip(tmp_path: Path):
    p = ProcedureDescription(
        schema="dbo",
        name="GetUserById",
        body="CREATE PROCEDURE ... BEGIN SELECT 1 END",
        parameters=[
            Parameter(name="@id", data_type="INT", direction="in"),
            Parameter(name="@out", data_type="NVARCHAR(50)", direction="out", default=None),
        ],
        dependencies_references=["dbo.Users"],
    )
    out = write_procedure(p, tmp_path, source_path=Path("p.sql"), parsed_at=PARSED_AT)
    assert read_procedure(out) == p


def test_function_round_trip(tmp_path: Path):
    f = FunctionDescription(
        schema="dbo",
        name="FullName",
        body="CREATE FUNCTION ... RETURNS NVARCHAR(50) AS BEGIN RETURN @a END",
        parameters=[Parameter(name="@a", data_type="NVARCHAR(50)", direction="in")],
        return_type="NVARCHAR(50)",
        dependencies_references=[],
    )
    out = write_function(f, tmp_path, source_path=Path("f.sql"), parsed_at=PARSED_AT)
    assert read_function(out) == f


def test_index_round_trip(tmp_path: Path):
    idx = IndexDescription(
        schema="dbo",
        table="Users",
        name="IX_Users_Email",
        unique=True,
        clustered=False,
        columns=[
            IndexColumn(name="Email", direction="ASC"),
            IndexColumn(name="CreatedAt", direction="DESC"),
        ],
        include=["IsActive"],
        filter="Email IS NOT NULL",
        dependencies_references=["dbo.Users"],
    )
    out = write_index(idx, tmp_path, source_path=Path("ix.sql"), parsed_at=PARSED_AT)
    assert read_index(out) == idx


def test_alias_type_round_trip(tmp_path: Path):
    a = AliasTypeDescription(
        schema="dbo", name="EmailType", base_type="NVARCHAR(255)", nullable=False
    )
    out = write_alias_type(a, tmp_path, source_path=Path("e.sql"), parsed_at=PARSED_AT)
    back = read_type(out)
    assert isinstance(back, AliasTypeDescription)
    assert back == a


def test_table_type_round_trip(tmp_path: Path):
    t = TableTypeDescription(
        schema="dbo",
        name="tvp_X",
        columns=[
            Column(name="Id", data_type="INT", nullable=False),
            Column(name="Note", data_type="NVARCHAR(MAX)", nullable=True),
        ],
        dependencies_references=[],
    )
    out = write_table_type(t, tmp_path, source_path=Path("t.sql"), parsed_at=PARSED_AT)
    back = read_type(out)
    assert isinstance(back, TableTypeDescription)
    assert back == t


def test_synonym_round_trip(tmp_path: Path):
    s = SynonymDescription(
        schema="dbo",
        name="UsersSyn",
        target_schema="dbo",
        target_name="Users",
        dependencies_references=["dbo.Users"],
    )
    out = write_synonym(s, tmp_path, source_path=Path("s.sql"), parsed_at=PARSED_AT)
    assert read_synonym(out) == s


def test_read_type_dispatches_on_kind(tmp_path: Path):
    """`read_type` must return the correct dataclass based on the `kind` field."""
    a = AliasTypeDescription(schema="dbo", name="A", base_type="INT")
    write_alias_type(a, tmp_path, source_path=Path("a.sql"), parsed_at=PARSED_AT)
    t = TableTypeDescription(schema="dbo", name="T")
    write_table_type(t, tmp_path, source_path=Path("t.sql"), parsed_at=PARSED_AT)
    assert isinstance(read_type(tmp_path / "types" / "dbo.A.toml"), AliasTypeDescription)
    assert isinstance(read_type(tmp_path / "types" / "dbo.T.toml"), TableTypeDescription)
