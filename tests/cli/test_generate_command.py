from pathlib import Path

from typer.testing import CliRunner

from tsql_util.cli import app
from tsql_util.describe import writer
from tsql_util.schema import Column, TableDescription

runner = CliRunner()

TEMPLATE_DIR = Path(__file__).parent.parent / "fixtures" / "templates" / "markdown_doc"


def _write_table(root: Path) -> None:
    t = TableDescription(
        schema="dbo",
        name="Users",
        columns=[
            Column(name="Id", data_type="INT", nullable=False),
            Column(name="Email", data_type="NVARCHAR(255)", nullable=True),
        ],
    )
    writer.write_table(t, root, source_path=Path("x.sql"), parsed_at="2024-01-01T00:00:00Z")


def test_generate_produces_output_files(tmp_path):
    desc_dir = tmp_path / "desc"
    out_dir = tmp_path / "out"
    _write_table(desc_dir)

    result = runner.invoke(
        app,
        ["generate", str(desc_dir), "--template", str(TEMPLATE_DIR), "-o", str(out_dir)],
    )
    assert result.exit_code == 0, result.output
    files = list(out_dir.rglob("*"))
    assert any(f.is_file() for f in files)
    content = next(f for f in files if f.is_file()).read_text()
    assert "Users" in content
