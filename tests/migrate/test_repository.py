"""Tests for repository.py: discovery and status computation."""

from __future__ import annotations

from pathlib import Path

import pytest

from tsql_util.migrate.migration import checksum_of
from tsql_util.migrate.repository import (
    AppliedRow,
    StatusRow,
    compute_status,
    discover_migrations,
    has_pending_or_drift,
    pending,
)


def _write_migration(directory: Path, version: str, name: str, up_sql: str = "SELECT 1;") -> Path:
    """Helper to write a well-formed migration file."""
    filename = f"{version}_{name}.sql"
    path = directory / filename
    path.write_text(
        f"-- migrate:up\n{up_sql}\n-- migrate:down\n-- reverse\n",
        encoding="utf-8",
    )
    return path


# ---------------------------------------------------------------------------
# discover_migrations
# ---------------------------------------------------------------------------


def test_discover_migrations_ordering(tmp_path: Path):
    _write_migration(tmp_path, "20260620_120000", "second")
    _write_migration(tmp_path, "20260619_080000", "first")
    _write_migration(tmp_path, "20260621_000000", "third")
    result = discover_migrations(tmp_path)
    assert [m.version for m in result] == [
        "20260619_080000",
        "20260620_120000",
        "20260621_000000",
    ]


def test_discover_migrations_skips_non_matching(tmp_path: Path):
    _write_migration(tmp_path, "20260620_120000", "valid")
    (tmp_path / "not_a_migration.sql").write_text("SELECT 1;", encoding="utf-8")
    (tmp_path / "README.md").write_text("# hi", encoding="utf-8")
    result = discover_migrations(tmp_path)
    assert len(result) == 1
    assert result[0].version == "20260620_120000"


def test_discover_migrations_empty_dir(tmp_path: Path):
    result = discover_migrations(tmp_path)
    assert result == []


# ---------------------------------------------------------------------------
# compute_status
# ---------------------------------------------------------------------------


def test_compute_status_all_pending(tmp_path: Path):
    _write_migration(tmp_path, "20260620_120000", "a")
    migrations = discover_migrations(tmp_path)
    rows = compute_status(migrations, {})
    assert len(rows) == 1
    assert rows[0].state == "pending"
    assert rows[0].applied_at == ""


def test_compute_status_applied(tmp_path: Path):
    up_sql = "CREATE TABLE dbo.A (id INT);"
    _write_migration(tmp_path, "20260620_120000", "a", up_sql)
    migrations = discover_migrations(tmp_path)
    applied = {
        "20260620_120000": AppliedRow(
            version="20260620_120000",
            name="a",
            applied_at="2026-06-20T12:00:00Z",
            checksum=checksum_of(up_sql),
        )
    }
    rows = compute_status(migrations, applied)
    assert rows[0].state == "applied"
    assert rows[0].applied_at == "2026-06-20T12:00:00Z"


def test_compute_status_drifted(tmp_path: Path):
    _write_migration(tmp_path, "20260620_120000", "a", "SELECT 1;")
    migrations = discover_migrations(tmp_path)
    applied = {
        "20260620_120000": AppliedRow(
            version="20260620_120000",
            name="a",
            applied_at="2026-06-20T12:00:00Z",
            checksum="different_checksum",
        )
    }
    rows = compute_status(migrations, applied)
    assert rows[0].state == "drifted"


def test_compute_status_missing(tmp_path: Path):
    migrations: list = []
    applied = {
        "20260620_120000": AppliedRow(
            version="20260620_120000",
            name="a",
            applied_at="2026-06-20T12:00:00Z",
            checksum="abc",
        )
    }
    rows = compute_status(migrations, applied)
    assert len(rows) == 1
    assert rows[0].state == "missing"
    assert rows[0].version == "20260620_120000"


def test_compute_status_sorted_by_version(tmp_path: Path):
    _write_migration(tmp_path, "20260621_000000", "b")
    _write_migration(tmp_path, "20260619_000000", "a")
    migrations = discover_migrations(tmp_path)
    applied = {
        "20260620_120000": AppliedRow(
            version="20260620_120000",
            name="missing",
            applied_at="2026-06-20T12:00:00Z",
            checksum="x",
        )
    }
    rows = compute_status(migrations, applied)
    versions = [r.version for r in rows]
    assert versions == sorted(versions)


def test_compute_status_mixed(tmp_path: Path):
    up_sql = "SELECT 1;"
    _write_migration(tmp_path, "20260619_000000", "first", up_sql)
    _write_migration(tmp_path, "20260620_000000", "second")
    migrations = discover_migrations(tmp_path)
    applied = {
        "20260619_000000": AppliedRow(
            version="20260619_000000",
            name="first",
            applied_at="2026-06-19T00:00:00Z",
            checksum=checksum_of(up_sql),
        )
    }
    rows = compute_status(migrations, applied)
    state_map = {r.version: r.state for r in rows}
    assert state_map["20260619_000000"] == "applied"
    assert state_map["20260620_000000"] == "pending"


# ---------------------------------------------------------------------------
# pending()
# ---------------------------------------------------------------------------


def test_pending_returns_unapplied(tmp_path: Path):
    _write_migration(tmp_path, "20260619_000000", "first")
    _write_migration(tmp_path, "20260620_000000", "second")
    migrations = discover_migrations(tmp_path)
    applied = {
        "20260619_000000": AppliedRow(
            version="20260619_000000",
            name="first",
            applied_at="",
            checksum="x",
        )
    }
    result = pending(migrations, applied)
    assert len(result) == 1
    assert result[0].version == "20260620_000000"


def test_pending_all_applied(tmp_path: Path):
    _write_migration(tmp_path, "20260619_000000", "first")
    migrations = discover_migrations(tmp_path)
    applied = {"20260619_000000": AppliedRow("20260619_000000", "first", "", "x")}
    assert pending(migrations, applied) == []


# ---------------------------------------------------------------------------
# has_pending_or_drift()
# ---------------------------------------------------------------------------


def test_has_pending_or_drift_all_applied():
    rows = [StatusRow(version="v1", name="a", state="applied", applied_at="now")]
    assert not has_pending_or_drift(rows)


def test_has_pending_or_drift_pending():
    rows = [StatusRow(version="v1", name="a", state="pending")]
    assert has_pending_or_drift(rows)


def test_has_pending_or_drift_drifted():
    rows = [StatusRow(version="v1", name="a", state="drifted", applied_at="now")]
    assert has_pending_or_drift(rows)


def test_has_pending_or_drift_missing():
    rows = [StatusRow(version="v1", name="a", state="missing")]
    assert has_pending_or_drift(rows)


def test_has_pending_or_drift_empty():
    assert not has_pending_or_drift([])


# ---------------------------------------------------------------------------
# initializer: tested via a dedicated helper below (uses tmp_path)
# ---------------------------------------------------------------------------


def test_initializer_creates_files(tmp_path: Path):
    from tsql_util.migrate.initializer import init_project

    written = init_project(tmp_path)
    paths = [p.name for p in written]
    assert "migrate.toml" in paths
    assert (tmp_path / "migrate.toml").exists()
    assert (tmp_path / "migrations").is_dir()


def test_initializer_raises_on_re_init(tmp_path: Path):
    from tsql_util.migrate.initializer import init_project

    init_project(tmp_path)
    with pytest.raises(FileExistsError):
        init_project(tmp_path)


def test_initializer_force_overwrites(tmp_path: Path):
    from tsql_util.migrate.initializer import init_project

    init_project(tmp_path)
    # Should not raise
    written = init_project(tmp_path, force=True)
    assert any(p.name == "migrate.toml" for p in written)
