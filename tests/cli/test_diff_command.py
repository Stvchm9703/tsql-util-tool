from pathlib import Path

from typer.testing import CliRunner

from tsql_util.cli import app
from tsql_util.describe import writer
from tsql_util.schema import Column, TableDescription

runner = CliRunner()


def _write_table(root: Path, schema: str, name: str, cols: list[Column]) -> None:
    t = TableDescription(schema=schema, name=name, columns=cols)
    writer.write_table(t, root, source_path=Path("x.sql"), parsed_at="2024-01-01T00:00:00Z")


def test_diff_added_column_produces_alter_table(tmp_path):
    desc_a = tmp_path / "a"
    desc_b = tmp_path / "b"
    out = tmp_path / "migration.sql"

    _write_table(desc_a, "dbo", "Users", [Column(name="Id", data_type="INT", nullable=False)])
    _write_table(
        desc_b,
        "dbo",
        "Users",
        [
            Column(name="Id", data_type="INT", nullable=False),
            Column(name="Email", data_type="NVARCHAR(255)", nullable=False),
        ],
    )

    result = runner.invoke(app, ["diff", str(desc_a), str(desc_b), "-o", str(out)])
    assert result.exit_code == 0
    sql = out.read_text()
    assert "ALTER TABLE" in sql
    assert "Email" in sql
