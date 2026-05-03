from pathlib import Path
from tempfile import TemporaryDirectory

from typer.testing import CliRunner

from tsql_util.cli import app

runner = CliRunner()


def test_help_lists_subcommands():
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    for cmd in ("parse", "diff", "backup", "restore", "generate", "init-template"):
        assert cmd in result.stdout


def test_parse_help():
    result = runner.invoke(app, ["parse", "--help"])
    assert result.exit_code == 0
    assert "ddl-dir" in result.stdout.lower()


def test_parse_invocation():
    with TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        ddl_dir = tmp_path / "ddl"
        output_dir = tmp_path / "output"
        ddl_dir.mkdir()
        output_dir.mkdir()

        result = runner.invoke(app, ["parse", str(ddl_dir), "-o", str(output_dir)])
        assert result.exit_code == 1
        assert "not implemented" in result.stdout


def test_diff_invocation():
    with TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        a_dir = tmp_path / "a"
        b_dir = tmp_path / "b"
        output_dir = tmp_path / "output"
        a_dir.mkdir()
        b_dir.mkdir()
        output_dir.mkdir()

        result = runner.invoke(app, ["diff", str(a_dir), str(b_dir), "-o", str(output_dir)])
        assert result.exit_code == 1


def test_backup_invocation():
    with TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        output_dir = tmp_path / "output"
        output_dir.mkdir()

        result = runner.invoke(app, ["backup", "-o", str(output_dir)])
        assert result.exit_code == 1


def test_restore_invocation():
    with TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        desc_dir = tmp_path / "desc"
        desc_dir.mkdir()

        result = runner.invoke(app, ["restore", str(desc_dir)])
        assert result.exit_code == 1


def test_generate_invocation():
    with TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        desc_dir = tmp_path / "desc"
        template_dir = tmp_path / "template"
        output_dir = tmp_path / "output"
        desc_dir.mkdir()
        template_dir.mkdir()
        output_dir.mkdir()

        result = runner.invoke(
            app,
            ["generate", str(desc_dir), "--template", str(template_dir), "-o", str(output_dir)],
        )
        assert result.exit_code == 1


def test_init_template_invocation():
    with TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        output_dir = tmp_path / "output"
        output_dir.mkdir()

        result = runner.invoke(app, ["init-template", "-o", str(output_dir)])
        assert result.exit_code == 1
