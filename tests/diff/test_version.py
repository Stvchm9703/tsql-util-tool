"""Tests for schema version checking utilities."""

from __future__ import annotations

from pathlib import Path

from tsql_util.diff.loader import DescriptionSet
from tsql_util.diff.version import (
    VersionReport,
    check_versions,
    extract_schema_version,
)
from tsql_util.schema.meta import SCHEMA_VERSION, DatabaseMeta, ToolMeta

# ---------------------------------------------------------------------------
# check_versions — pure function tests
# ---------------------------------------------------------------------------


class TestCheckVersionsMatch:
    """Both source and target are known and equal to current."""

    def test_all_match(self):
        report = check_versions(current=1, source=1, target=1)
        assert report.current == 1
        assert report.source == 1
        assert report.target == 1
        assert report.versions_match is True
        assert report.source_drifts is False
        assert report.target_drifts is False
        assert report.source_unknown is False
        assert report.target_unknown is False
        assert report.has_drift is False

    def test_source_target_match_but_drift_from_current(self):
        """source == target but both are old — versions_match True, has_drift True."""
        report = check_versions(current=2, source=1, target=1)
        assert report.versions_match is True
        assert report.source_drifts is True
        assert report.target_drifts is True
        assert report.has_drift is True


class TestCheckVersionsDrift:
    """Versions differ from current tool version."""

    def test_source_drifts(self):
        report = check_versions(current=2, source=1, target=2)
        assert report.versions_match is False
        assert report.source_drifts is True
        assert report.target_drifts is False
        assert report.has_drift is True

    def test_target_drifts(self):
        report = check_versions(current=2, source=2, target=1)
        assert report.versions_match is False
        assert report.source_drifts is False
        assert report.target_drifts is True
        assert report.has_drift is True

    def test_both_drift_differently(self):
        report = check_versions(current=3, source=1, target=2)
        assert report.versions_match is False
        assert report.source_drifts is True
        assert report.target_drifts is True
        assert report.has_drift is True


class TestCheckVersionsUnknown:
    """Meta is absent — version is None (unknown)."""

    def test_source_unknown(self):
        report = check_versions(current=1, source=None, target=1)
        assert report.source_unknown is True
        assert report.target_unknown is False
        assert report.versions_match is False
        assert report.has_drift is True

    def test_target_unknown(self):
        report = check_versions(current=1, source=1, target=None)
        assert report.source_unknown is False
        assert report.target_unknown is True
        assert report.versions_match is False
        assert report.has_drift is True

    def test_both_unknown(self):
        report = check_versions(current=1, source=None, target=None)
        assert report.source_unknown is True
        assert report.target_unknown is True
        assert report.versions_match is False
        assert report.has_drift is True


# ---------------------------------------------------------------------------
# extract_schema_version helper
# ---------------------------------------------------------------------------


def _make_ds_with_version(version: int) -> DescriptionSet:
    """Build a minimal DescriptionSet carrying the given schema version."""
    tool_meta = ToolMeta(
        schema_version=version,
        backup_time="2024-01-01T00:00:00Z",
        source="parse",
        sqlglot_version="0.0.0",
    )
    db_meta = DatabaseMeta(name="TestDb", tool=tool_meta)
    ds = DescriptionSet(meta=db_meta)
    return ds


def _make_ds_no_meta() -> DescriptionSet:
    return DescriptionSet()


def _make_ds_meta_no_tool() -> DescriptionSet:
    db_meta = DatabaseMeta(name="TestDb", tool=None)
    return DescriptionSet(meta=db_meta)


class TestExtractSchemaVersion:
    def test_returns_version_when_present(self):
        ds = _make_ds_with_version(1)
        assert extract_schema_version(ds) == 1

    def test_returns_none_when_meta_is_none(self):
        ds = _make_ds_no_meta()
        assert extract_schema_version(ds) is None

    def test_returns_none_when_tool_is_none(self):
        ds = _make_ds_meta_no_tool()
        assert extract_schema_version(ds) is None

    def test_returns_non_default_version(self):
        ds = _make_ds_with_version(42)
        assert extract_schema_version(ds) == 42


# ---------------------------------------------------------------------------
# SCHEMA_VERSION constant
# ---------------------------------------------------------------------------


class TestSchemaVersionConstant:
    def test_constant_is_positive_int(self):
        assert isinstance(SCHEMA_VERSION, int)
        assert SCHEMA_VERSION >= 1

    def test_constant_is_current_version(self):
        """Sanity check on the current tool schema version (bumped to 2 for ViewColumn)."""
        assert SCHEMA_VERSION == 2


# ---------------------------------------------------------------------------
# VersionReport dataclass structure
# ---------------------------------------------------------------------------


class TestVersionReportDataclass:
    def test_is_dataclass(self):
        report = VersionReport(current=1, source=1, target=1)
        assert report.current == 1
        assert report.source == 1
        assert report.target == 1

    def test_source_none_allowed(self):
        report = VersionReport(current=1, source=None, target=1)
        assert report.source is None

    def test_target_none_allowed(self):
        report = VersionReport(current=1, source=1, target=None)
        assert report.target is None


# ---------------------------------------------------------------------------
# CLI smoke test via Typer CliRunner
# ---------------------------------------------------------------------------


def _write_minimal_meta(path: Path, schema_version: int) -> None:
    """Write a minimal meta.toml to the given directory."""
    import tomllib  # noqa: F401 — just to confirm it's available

    # Write by hand since we don't want to depend on the writer module
    meta_toml = (
        f'[database]\nname = "TestDb"\n\n'
        f"[tool]\n"
        f'schema_version = {schema_version}\n'
        f'backup_time = "2024-01-01T00:00:00Z"\n'
        f'source = "parse"\n'
        f'sqlglot_version = "0.0.0"\n'
    )
    (path / "meta.toml").write_text(meta_toml, encoding="utf-8")


class TestVersionCheckCommand:
    def test_matching_versions_exit_zero(self, tmp_path):
        from typer.testing import CliRunner

        from tsql_util.cli import app

        src = tmp_path / "src"
        tgt = tmp_path / "tgt"
        src.mkdir()
        tgt.mkdir()
        _write_minimal_meta(src, SCHEMA_VERSION)
        _write_minimal_meta(tgt, SCHEMA_VERSION)

        runner = CliRunner()
        result = runner.invoke(app, ["version-check", str(src), str(tgt)])
        assert result.exit_code == 0, result.output
        assert "match" in result.output.lower() or "ok" in result.output.lower()

    def test_drift_exits_nonzero(self, tmp_path):
        from typer.testing import CliRunner

        from tsql_util.cli import app

        src = tmp_path / "src"
        tgt = tmp_path / "tgt"
        src.mkdir()
        tgt.mkdir()
        _write_minimal_meta(src, 1)
        _write_minimal_meta(tgt, 99)

        runner = CliRunner()
        result = runner.invoke(app, ["version-check", str(src), str(tgt)])
        assert result.exit_code != 0

    def test_unknown_meta_reported(self, tmp_path):
        from typer.testing import CliRunner

        from tsql_util.cli import app

        src = tmp_path / "src"
        tgt = tmp_path / "tgt"
        src.mkdir()
        tgt.mkdir()
        # No meta.toml in either directory — both unknown

        runner = CliRunner()
        result = runner.invoke(app, ["version-check", str(src), str(tgt)])
        assert result.exit_code != 0
        assert "unknown" in result.output.lower()
