import tomllib
from pathlib import Path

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


def _read(p: Path) -> tuple[str, dict]:
    text = p.read_text(encoding="utf-8")
    return text, tomllib.loads(text)


def test_write_meta_round_trips_and_has_header(tmp_path: Path):
    m = DatabaseMeta(
        name="MyDb",
        collation="SQL_Latin1_General_CP1_CI_AS",
        compatibility_level=140,
        tool=ToolMeta(
            schema_version=1,
            backup_time=PARSED_AT,
            source="parse",
            sqlglot_version="25.0.0",
        ),
    )
    out = write_meta(m, tmp_path)
    assert out == tmp_path / "meta.toml"
    text, data = _read(out)
    assert text.startswith("# tsql-util description: database metadata")
    assert "# Generated:" in text
    assert data["database"]["name"] == "MyDb"
    assert data["database"]["compatibility_level"] == 140
    assert data["tool"]["source"] == "parse"
    assert data["tool"]["schema_version"] == 1


def test_write_table_with_columns_and_constraints(tmp_path: Path):
    t = TableDescription(
        schema="dbo",
        name="Users",
        columns=[
            Column(
                name="Id",
                data_type="INT",
                nullable=False,
                identity=Identity(seed=1, increment=1),
            ),
            Column(name="Email", data_type="NVARCHAR(255)", nullable=False, default="''"),
        ],
        constraints=[
            Constraint(
                type=ConstraintType.PRIMARY_KEY,
                name="PK_Users",
                columns=["Id"],
                clustered=True,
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
        ],
        dependencies_references=["dbo.Organizations"],
    )
    out = write_table(t, tmp_path, source_path=Path("Users.sql"), parsed_at=PARSED_AT)
    assert out == tmp_path / "tables" / "dbo.Users.toml"
    text, data = _read(out)
    assert text.startswith("# Table: dbo.Users")
    assert "# Source: Users.sql" in text
    assert f"# Parsed: {PARSED_AT}" in text
    assert data["table"]["schema"] == "dbo"
    assert data["table"]["name"] == "Users"
    cols = data["table"]["columns"]
    assert [c["name"] for c in cols] == ["Id", "Email"]
    assert cols[0]["nullable"] is False
    assert cols[0]["identity"] == {"seed": 1, "increment": 1}
    assert cols[1]["default"] == "''"
    pk = next(c for c in data["table"]["constraints"] if c["type"] == "primary_key")
    assert pk["clustered"] is True
    fk = next(c for c in data["table"]["constraints"] if c["type"] == "foreign_key")
    assert fk["ref_table"] == "Organizations"
    assert fk["on_delete"] == "NO ACTION"
    assert data["dependencies"]["references"] == ["dbo.Organizations"]


def test_write_view_preserves_body_as_multiline(tmp_path: Path):
    v = ViewDescription(
        schema="dbo",
        name="ActiveUsers",
        body="CREATE VIEW dbo.ActiveUsers AS\nSELECT Id FROM dbo.Users;",
        dependencies_references=["dbo.Users"],
    )
    out = write_view(v, tmp_path, source_path=Path("AU.sql"), parsed_at=PARSED_AT)
    text, data = _read(out)
    assert text.startswith("# View: dbo.ActiveUsers")
    assert data["view"]["body"].startswith("CREATE VIEW")
    assert "SELECT Id FROM dbo.Users" in data["view"]["body"]
    assert data["dependencies"]["references"] == ["dbo.Users"]


def test_write_view_columns_as_array_of_tables(tmp_path: Path):
    v = ViewDescription(
        schema="dbo",
        name="IpcSummary",
        body="CREATE VIEW dbo.IpcSummary AS SELECT Id, X + Y AS TotalQty FROM dbo.IpcDetail",
        columns=[
            ViewColumn(
                name="Id",
                source_schema="dbo",
                source_object="IpcDetail",
                source_column="Id",
                source_kind="table",
            ),
            ViewColumn(name="TotalQty"),  # computed — source_* omitted
        ],
    )
    out = write_view(v, tmp_path, source_path=Path("ipc.sql"), parsed_at=PARSED_AT)
    _, data = _read(out)
    cols = data["view"]["columns"]
    assert cols[0] == {
        "name": "Id",
        "source_schema": "dbo",
        "source_object": "IpcDetail",
        "source_column": "Id",
        "source_kind": "table",
    }
    # Computed column: only `name`, no source_* keys (keeps diffs quiet).
    assert cols[1] == {"name": "TotalQty"}


def test_write_procedure_with_parameters(tmp_path: Path):
    p = ProcedureDescription(
        schema="dbo",
        name="GetUserById",
        body="CREATE PROCEDURE dbo.GetUserById @id INT AS BEGIN SELECT 1; END",
        parameters=[Parameter(name="@id", data_type="INT", direction="in")],
        dependencies_references=["dbo.Users"],
    )
    out = write_procedure(p, tmp_path, source_path=Path("p.sql"), parsed_at=PARSED_AT)
    _, data = _read(out)
    assert data["procedure"]["name"] == "GetUserById"
    assert data["procedure"]["parameters"][0]["name"] == "@id"
    assert data["procedure"]["parameters"][0]["direction"] == "in"


def test_write_function_with_return_type(tmp_path: Path):
    f = FunctionDescription(
        schema="dbo",
        name="FullName",
        body=(
            "CREATE FUNCTION dbo.FullName(@a NVARCHAR(50))"
            " RETURNS NVARCHAR(50) AS BEGIN RETURN @a END"
        ),
        parameters=[Parameter(name="@a", data_type="NVARCHAR(50)", direction="in")],
        return_type="NVARCHAR(50)",
    )
    out = write_function(f, tmp_path, source_path=Path("f.sql"), parsed_at=PARSED_AT)
    _, data = _read(out)
    assert data["function"]["name"] == "FullName"
    assert data["function"]["return_type"] == "NVARCHAR(50)"


def test_write_index_with_columns_and_filter(tmp_path: Path):
    idx = IndexDescription(
        schema="dbo",
        table="Users",
        name="IX_Users_Email",
        unique=True,
        clustered=False,
        columns=[IndexColumn(name="Email", direction="ASC")],
        filter="Email IS NOT NULL",
        dependencies_references=["dbo.Users"],
    )
    out = write_index(idx, tmp_path, source_path=Path("ix.sql"), parsed_at=PARSED_AT)
    assert out == tmp_path / "indexes" / "dbo.Users.IX_Users_Email.toml"
    _, data = _read(out)
    assert data["index"]["unique"] is True
    assert data["index"]["clustered"] is False
    assert data["index"]["columns"][0] == {"name": "Email", "direction": "ASC"}
    assert data["index"]["filter"] == "Email IS NOT NULL"


def test_write_alias_type(tmp_path: Path):
    a = AliasTypeDescription(
        schema="dbo", name="EmailType", base_type="NVARCHAR(255)", nullable=False
    )
    out = write_alias_type(a, tmp_path, source_path=Path("e.sql"), parsed_at=PARSED_AT)
    assert out == tmp_path / "types" / "dbo.EmailType.toml"
    text, data = _read(out)
    assert "# Type: dbo.EmailType" in text
    assert "# Kind: alias" in text
    assert data["type"]["kind"] == "alias"
    assert data["type"]["base_type"] == "NVARCHAR(255)"
    assert data["type"]["nullable"] is False


def test_write_table_type_tvp(tmp_path: Path):
    t = TableTypeDescription(
        schema="dbo",
        name="tvp_X",
        columns=[
            Column(name="Id", data_type="INT", nullable=False),
            Column(name="Note", data_type="NVARCHAR(MAX)", nullable=True),
        ],
    )
    out = write_table_type(t, tmp_path, source_path=Path("tvp.sql"), parsed_at=PARSED_AT)
    assert out == tmp_path / "types" / "dbo.tvp_X.toml"
    text, data = _read(out)
    assert "# Type: dbo.tvp_X" in text
    assert "# Kind: table" in text
    assert data["type"]["kind"] == "table"
    cols = data["type"]["columns"]
    assert [c["name"] for c in cols] == ["Id", "Note"]


def test_write_synonym(tmp_path: Path):
    s = SynonymDescription(
        schema="dbo",
        name="UsersSyn",
        target_schema="dbo",
        target_name="Users",
        dependencies_references=["dbo.Users"],
    )
    out = write_synonym(s, tmp_path, source_path=Path("s.sql"), parsed_at=PARSED_AT)
    assert out == tmp_path / "synonyms" / "dbo.UsersSyn.toml"
    _, data = _read(out)
    assert data["synonym"]["target_table"] == "Users"
    assert data["synonym"]["target_schema"] == "dbo"


# --- Safety-net tests: bodies with \r\n and triple blank lines must produce valid TOML ---


def test_write_procedure_body_with_crlf_and_triple_blanks_yields_valid_toml(tmp_path: Path):
    """A procedure body containing CRLF and multiple blank lines must write valid TOML."""
    dirty_body = (
        "CREATE PROCEDURE dbo.Dirty @id INT\r\nAS\r\n"
        "BEGIN\r\n"
        "\r\n"
        "\r\n"
        "\r\n"
        "    SELECT @id\r\n"
        "END\r\n"
    )
    p = ProcedureDescription(
        schema="dbo",
        name="Dirty",
        body=dirty_body,
        parameters=[Parameter(name="@id", data_type="INT", direction="in")],
        dependencies_references=[],
    )
    out = write_procedure(p, tmp_path, source_path=Path("dirty.sql"), parsed_at=PARSED_AT)
    # Must be re-readable via tomllib (no TOMLDecodeError)
    text, data = _read(out)
    assert "\r" not in text, "Written TOML contains raw \\r characters"
    body = data["procedure"]["body"]
    assert "\r" not in body
    # Collapsed blank lines: no two consecutive blank lines
    lines = body.split("\n")
    for i in range(len(lines) - 1):
        assert not (lines[i] == "" and lines[i + 1] == ""), (
            f"Found consecutive blank lines in written body at {i}, {i + 1}"
        )


def test_write_function_body_with_crlf_yields_valid_toml(tmp_path: Path):
    """A function body with CRLF line endings must produce valid, readable TOML."""
    crlf_body = (
        "CREATE FUNCTION dbo.CrlfFn(@a INT)\r\n"
        "RETURNS INT\r\nAS\r\nBEGIN\r\n"
        "    RETURN @a\r\n"
        "END\r\n"
    )
    f = FunctionDescription(
        schema="dbo",
        name="CrlfFn",
        body=crlf_body,
        parameters=[Parameter(name="@a", data_type="INT", direction="in")],
        return_type="INT",
    )
    out = write_function(f, tmp_path, source_path=Path("crlfn.sql"), parsed_at=PARSED_AT)
    text, data = _read(out)
    assert "\r" not in text
    assert "\r" not in data["function"]["body"]


def test_write_view_body_with_crlf_yields_valid_toml(tmp_path: Path):
    """A view body with CRLF line endings must produce valid, readable TOML."""
    crlf_body = "CREATE VIEW dbo.CrlfView AS\r\nSELECT Id\r\nFROM dbo.Users\r\n"
    v = ViewDescription(
        schema="dbo",
        name="CrlfView",
        body=crlf_body,
        dependencies_references=["dbo.Users"],
    )
    out = write_view(v, tmp_path, source_path=Path("cv.sql"), parsed_at=PARSED_AT)
    text, data = _read(out)
    assert "\r" not in text
    assert "\r" not in data["view"]["body"]
