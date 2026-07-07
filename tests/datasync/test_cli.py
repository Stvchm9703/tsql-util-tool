"""CLI-level tests for `tsql-util datasync`."""

from __future__ import annotations

import csv
from datetime import UTC, datetime
from pathlib import Path

from typer.testing import CliRunner

from tsql_util.cli import app
from tsql_util.describe import writer as describe_writer
from tsql_util.migrate.config import DataSyncTable, MigrateConfig, write_config
from tsql_util.schema.base import Column
from tsql_util.schema.table import TableDescription

runner = CliRunner()


def _write_csv(dir_: Path, schema: str, name: str, header: list[str], rows: list[list[str]]) -> None:
    data_dir = dir_ / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    with (data_dir / f"{schema}.{name}.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        for row in rows:
            w.writerow(row)


def _setup_target_table(target_dir: Path) -> None:
    table = TableDescription(
        schema="dbo",
        name="SystemParameter",
        columns=[
            Column(name="ParamName", data_type="nvarchar(100)"),
            Column(name="ParamValue", data_type="nvarchar(200)"),
        ],
    )
    parsed_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    describe_writer.write_table(table, target_dir, source_path=target_dir, parsed_at=parsed_at)


def test_datasync_missing_config_exits_1(tmp_path: Path):
    project = tmp_path / "project"
    project.mkdir()
    write_config(MigrateConfig(), project)  # no data_sync_tables

    source = tmp_path / "source"
    target = tmp_path / "target"
    source.mkdir()
    target.mkdir()

    result = runner.invoke(
        app,
        ["datasync", str(source), str(target), "-o", str(tmp_path / "out.sql"), "-C", str(project)],
    )
    assert result.exit_code == 1


def test_datasync_missing_csv_exits_1(tmp_path: Path):
    project = tmp_path / "project"
    project.mkdir()
    write_config(
        MigrateConfig(
            data_sync_tables=[DataSyncTable(table="dbo.SystemParameter", key_columns=["ParamName"])]
        ),
        project,
    )

    source = tmp_path / "source"
    target = tmp_path / "target"
    source.mkdir()
    target.mkdir()
    _setup_target_table(target)
    # no CSVs written -> missing CSV on both sides

    result = runner.invoke(
        app,
        ["datasync", str(source), str(target), "-o", str(tmp_path / "out.sql"), "-C", str(project)],
    )
    assert result.exit_code == 1


def test_datasync_missing_key_columns_exits_1(tmp_path: Path):
    project = tmp_path / "project"
    project.mkdir()
    write_config(
        MigrateConfig(
            data_sync_tables=[DataSyncTable(table="dbo.SystemParameter", key_columns=[])]
        ),
        project,
    )

    source = tmp_path / "source"
    target = tmp_path / "target"
    source.mkdir()
    target.mkdir()
    _setup_target_table(target)
    header = ["ParamName", "ParamValue"]
    _write_csv(source, "dbo", "SystemParameter", header, [])
    _write_csv(target, "dbo", "SystemParameter", header, [["MaxRetries", "5"]])

    result = runner.invoke(
        app,
        ["datasync", str(source), str(target), "-o", str(tmp_path / "out.sql"), "-C", str(project)],
    )
    assert result.exit_code == 1


def test_datasync_happy_path_writes_upsert_only_merge(tmp_path: Path):
    project = tmp_path / "project"
    project.mkdir()
    write_config(
        MigrateConfig(
            data_sync_tables=[DataSyncTable(table="dbo.SystemParameter", key_columns=["ParamName"])]
        ),
        project,
    )

    source = tmp_path / "source"
    target = tmp_path / "target"
    source.mkdir()
    target.mkdir()
    _setup_target_table(target)
    header = ["ParamName", "ParamValue"]
    _write_csv(source, "dbo", "SystemParameter", header, [["MaxRetries", "3"]])
    _write_csv(
        target, "dbo", "SystemParameter", header,
        [["MaxRetries", "5"], ["FeatureFlag", "__NULL__"]],
    )

    out = tmp_path / "out.sql"
    result = runner.invoke(
        app,
        ["datasync", str(source), str(target), "-o", str(out), "-C", str(project)],
    )
    assert result.exit_code == 0, result.stdout
    assert out.exists()
    sql = out.read_text(encoding="utf-8")
    assert "MERGE [dbo].[SystemParameter] AS tgt" in sql
    assert "BY SOURCE" not in sql
    assert "NULL" in sql
