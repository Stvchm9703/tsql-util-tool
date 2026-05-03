import tomllib
from pathlib import Path

from typer.testing import CliRunner

from tsql_util.cli import app

REPO = Path(__file__).parent.parent.parent
DDL_FIXTURES = REPO / "tests" / "fixtures" / "ddl"

runner = CliRunner()


def test_parse_fixture_produces_meta_and_per_object_files(tmp_path: Path):
    result = runner.invoke(
        app,
        ["parse", str(DDL_FIXTURES), "-o", str(tmp_path), "--db-name", "TestDb"],
    )
    assert result.exit_code == 0, result.stdout

    # Meta must exist with parse-time fields.
    meta_path = tmp_path / "meta.toml"
    assert meta_path.exists()
    meta = tomllib.loads(meta_path.read_text())
    assert meta["database"]["name"] == "TestDb"
    assert meta["tool"]["source"] == "parse"
    assert meta["tool"]["schema_version"] == 1

    # We have 2 table fixtures (Users, Orders), 1 view (ActiveUsers),
    # 1 proc (GetUserById), 1 function (FullName), 1 index (IX_Users_Email),
    # 2 types (alias EmailType + TVP tvp_CashCountDetails), 1 synonym (UsersSyn).
    assert (tmp_path / "tables" / "dbo.Users.toml").exists()
    assert (tmp_path / "tables" / "dbo.Orders.toml").exists()
    assert (tmp_path / "views" / "dbo.ActiveUsers.toml").exists()
    assert (tmp_path / "procedures" / "dbo.GetUserById.toml").exists()
    assert (tmp_path / "functions" / "dbo.FullName.toml").exists()
    assert (tmp_path / "indexes" / "dbo.Users.IX_Users_Email.toml").exists()
    assert (tmp_path / "types" / "dbo.EmailType.toml").exists()
    assert (tmp_path / "types" / "dbo.tvp_CashCountDetails.toml").exists()
    assert (tmp_path / "synonyms" / "dbo.UsersSyn.toml").exists()


def test_parse_table_file_has_expected_shape(tmp_path: Path):
    result = runner.invoke(
        app,
        ["parse", str(DDL_FIXTURES), "-o", str(tmp_path), "--db-name", "TestDb"],
    )
    assert result.exit_code == 0
    users = tomllib.loads((tmp_path / "tables" / "dbo.Users.toml").read_text())
    assert users["table"]["name"] == "Users"
    col_names = [c["name"] for c in users["table"]["columns"]]
    assert "Id" in col_names and "Email" in col_names


def test_parse_tvp_kind_is_table(tmp_path: Path):
    result = runner.invoke(
        app,
        ["parse", str(DDL_FIXTURES), "-o", str(tmp_path), "--db-name", "TestDb"],
    )
    assert result.exit_code == 0
    tvp = tomllib.loads((tmp_path / "types" / "dbo.tvp_CashCountDetails.toml").read_text())
    assert tvp["type"]["kind"] == "table"
    col_names = [c["name"] for c in tvp["type"]["columns"]]
    assert "DeviceId" in col_names and "Denomination" in col_names


def test_parse_alias_type_kind_is_alias(tmp_path: Path):
    result = runner.invoke(
        app,
        ["parse", str(DDL_FIXTURES), "-o", str(tmp_path), "--db-name", "TestDb"],
    )
    assert result.exit_code == 0
    a = tomllib.loads((tmp_path / "types" / "dbo.EmailType.toml").read_text())
    assert a["type"]["kind"] == "alias"


def test_parse_with_empty_dir_succeeds(tmp_path: Path):
    empty = tmp_path / "empty_ddl"
    empty.mkdir()
    out = tmp_path / "out"
    result = runner.invoke(
        app,
        ["parse", str(empty), "-o", str(out), "--db-name", "EmptyDb"],
    )
    assert result.exit_code == 0
    assert (out / "meta.toml").exists()
    meta = tomllib.loads((out / "meta.toml").read_text())
    assert meta["database"]["name"] == "EmptyDb"
