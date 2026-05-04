from typer.testing import CliRunner

from tsql_util.cli import app

runner = CliRunner()


def test_init_template_creates_files(tmp_path):
    result = runner.invoke(app, ["init-template", "-o", str(tmp_path / "templates")])
    assert result.exit_code == 0, result.output
    out = tmp_path / "templates"
    assert any(out.rglob("*.j2")), "Expected at least one .j2 template file"
    assert (out / "README.md").exists()
