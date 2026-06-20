"""Offline CLI tests for the migrate sub-command group.

All DB-touching paths are monkeypatched so no live server is required.
"""

from __future__ import annotations

import contextlib
import re
from pathlib import Path
from unittest.mock import MagicMock, patch

from typer.testing import CliRunner

from tsql_util.cli import app
from tsql_util.migrate.repository import AppliedRow

runner = CliRunner()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


@contextlib.contextmanager
def _fake_connect():
    """A fake connector.connect() context manager that yields a MagicMock conn."""
    yield MagicMock()


# ---------------------------------------------------------------------------
# migrate init
# ---------------------------------------------------------------------------


def test_migrate_init_creates_files(tmp_path: Path) -> None:
    result = runner.invoke(app, ["migrate", "init", str(tmp_path)])
    assert result.exit_code == 0, result.output
    assert (tmp_path / "migrate.toml").exists()
    assert (tmp_path / "migrations").is_dir()


def test_migrate_init_reinit_without_force_exits_nonzero(tmp_path: Path) -> None:
    runner.invoke(app, ["migrate", "init", str(tmp_path)])
    result = runner.invoke(app, ["migrate", "init", str(tmp_path)])
    assert result.exit_code != 0


def test_migrate_init_reinit_with_force_succeeds(tmp_path: Path) -> None:
    runner.invoke(app, ["migrate", "init", str(tmp_path)])
    result = runner.invoke(app, ["migrate", "init", str(tmp_path), "--force"])
    assert result.exit_code == 0, result.output


# ---------------------------------------------------------------------------
# migrate new
# ---------------------------------------------------------------------------


def test_migrate_new_creates_file_with_correct_name(tmp_path: Path) -> None:
    # Initialise project first
    runner.invoke(app, ["migrate", "init", str(tmp_path)])

    result = runner.invoke(
        app, ["migrate", "new", "add_users", "-C", str(tmp_path)]
    )
    assert result.exit_code == 0, result.output

    mig_dir = tmp_path / "migrations"
    sql_files = list(mig_dir.glob("*.sql"))
    assert len(sql_files) == 1

    fname = sql_files[0].name
    # Must match YYYYMMDD_HHMMSS_add_users.sql
    assert re.match(r"^\d{8}_\d{6}_add_users\.sql$", fname), fname

    content = sql_files[0].read_text(encoding="utf-8")
    assert "-- migrate:up" in content
    assert "-- migrate:down" in content


def test_migrate_new_blank_has_no_sql_body(tmp_path: Path) -> None:
    runner.invoke(app, ["migrate", "init", str(tmp_path)])
    runner.invoke(app, ["migrate", "new", "blank_test", "-C", str(tmp_path)])
    mig_dir = tmp_path / "migrations"
    sql_file = next(mig_dir.glob("*.sql"))
    content = sql_file.read_text(encoding="utf-8")
    # Blank template: exactly the two markers with nothing between
    lines = [ln.strip() for ln in content.splitlines() if ln.strip()]
    assert lines == ["-- migrate:up", "-- migrate:down"]


def test_migrate_new_from_source_target(tmp_path: Path) -> None:
    runner.invoke(app, ["migrate", "init", str(tmp_path)])

    src_dir = tmp_path / "src_desc"
    tgt_dir = tmp_path / "tgt_desc"
    src_dir.mkdir()
    tgt_dir.mkdir()

    result = runner.invoke(
        app,
        [
            "migrate", "new", "from_diff",
            "-C", str(tmp_path),
            "--from-source", str(src_dir),
            "--from-target", str(tgt_dir),
        ],
    )
    assert result.exit_code == 0, result.output

    mig_dir = tmp_path / "migrations"
    sql_files = list(mig_dir.glob("*.sql"))
    assert len(sql_files) == 1
    content = sql_files[0].read_text(encoding="utf-8")
    assert "-- migrate:up" in content
    assert "-- migrate:down" in content


def test_migrate_new_only_one_of_source_target_exits_nonzero(tmp_path: Path) -> None:
    runner.invoke(app, ["migrate", "init", str(tmp_path)])
    src_dir = tmp_path / "src_desc"
    src_dir.mkdir()
    result = runner.invoke(
        app,
        [
            "migrate", "new", "bad",
            "-C", str(tmp_path),
            "--from-source", str(src_dir),
        ],
    )
    assert result.exit_code != 0


# ---------------------------------------------------------------------------
# migrate status (monkeypatched)
# ---------------------------------------------------------------------------


def _init_project_with_migration(tmp_path: Path) -> Path:
    """Helper: init a project and create one migration file."""
    runner.invoke(app, ["migrate", "init", str(tmp_path)])
    runner.invoke(app, ["migrate", "new", "first", "-C", str(tmp_path)])
    return tmp_path


def test_migrate_status_exit_code_pending_exits_1(tmp_path: Path) -> None:
    _init_project_with_migration(tmp_path)

    with (
        patch("tsql_util.cli.connector.connect", side_effect=_fake_connect),
        patch("tsql_util.cli.tracker.ensure_table"),
        patch("tsql_util.cli.tracker.applied_versions", return_value={}),
    ):
        result = runner.invoke(
            app,
            ["migrate", "status", "-C", str(tmp_path), "--exit-code"],
        )
    # pending migrations → exit code 1
    assert result.exit_code == 1


def test_migrate_status_quiet_prints_no_table(tmp_path: Path) -> None:
    _init_project_with_migration(tmp_path)

    with (
        patch("tsql_util.cli.connector.connect", side_effect=_fake_connect),
        patch("tsql_util.cli.tracker.ensure_table"),
        patch("tsql_util.cli.tracker.applied_versions", return_value={}),
    ):
        result = runner.invoke(
            app,
            ["migrate", "status", "-C", str(tmp_path), "--quiet"],
        )
    assert result.exit_code == 0
    # --quiet suppresses the table; output should be empty or just whitespace
    assert result.output.strip() == ""


def test_migrate_status_exit_code_0_when_all_applied(tmp_path: Path) -> None:
    _init_project_with_migration(tmp_path)

    # Read the migration file to get the real version and checksum
    from tsql_util.migrate import config as mcfg
    from tsql_util.migrate import repository as repo
    cfg = mcfg.read_config(tmp_path)
    mig_dir = mcfg.resolved_migrations_dir(tmp_path, cfg)
    migrations = repo.discover_migrations(mig_dir)
    assert migrations, "Expected at least one migration"
    m = migrations[0]
    fake_applied = {
        m.version: AppliedRow(
            version=m.version,
            name=m.name,
            applied_at="2026-01-01T00:00:00Z",
            checksum=m.checksum,
        )
    }

    with (
        patch("tsql_util.cli.connector.connect", side_effect=_fake_connect),
        patch("tsql_util.cli.tracker.ensure_table"),
        patch("tsql_util.cli.tracker.applied_versions", return_value=fake_applied),
    ):
        result = runner.invoke(
            app,
            ["migrate", "status", "-C", str(tmp_path), "--exit-code"],
        )
    assert result.exit_code == 0
