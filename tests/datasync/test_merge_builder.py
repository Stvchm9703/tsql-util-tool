"""Unit tests for tsql_util.datasync.merge_builder."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from tsql_util.datasync.merge_builder import DataSyncError, build_table_merge
from tsql_util.schema.base import Column, Identity
from tsql_util.schema.table import TableDescription


def _write_csv(dir_: Path, schema: str, name: str, header: list[str], rows: list[list[str]]) -> None:
    data_dir = dir_ / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    with (data_dir / f"{schema}.{name}.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        for row in rows:
            w.writerow(row)


def _table_desc(identity_col: str | None = None) -> TableDescription:
    columns = [
        Column(name="Id", data_type="int"),
        Column(name="ParamName", data_type="nvarchar(100)"),
        Column(name="ParamValue", data_type="nvarchar(200)"),
    ]
    if identity_col is not None:
        for c in columns:
            if c.name == identity_col:
                c.identity = Identity()
    return TableDescription(schema="dbo", name="SystemParameter", columns=columns)


# ---------------------------------------------------------------------------
# Upsert-only MERGE shape
# ---------------------------------------------------------------------------


def test_upsert_only_merge_shape_no_delete_by_source(tmp_path: Path):
    source_dir = tmp_path / "source"
    target_dir = tmp_path / "target"
    header = ["Id", "ParamName", "ParamValue"]
    _write_csv(source_dir, "dbo", "SystemParameter", header, [["1", "MaxRetries", "3"]])
    _write_csv(
        target_dir, "dbo", "SystemParameter", header,
        [["1", "MaxRetries", "5"], ["2", "FeatureFlag", "on"]],
    )

    sql = build_table_merge(source_dir, target_dir, _table_desc(), ["ParamName"])

    assert sql is not None
    assert "MERGE [dbo].[SystemParameter] AS tgt" in sql
    assert "USING (VALUES" in sql
    assert "WHEN MATCHED AND" in sql
    assert "WHEN NOT MATCHED THEN" in sql
    assert "BY SOURCE" not in sql
    # unchanged row (Id=1 already MaxRetries/3 vs new 5) IS a change -> included.
    assert "MaxRetries" in sql
    assert "FeatureFlag" in sql


def test_identical_rows_produce_no_merge(tmp_path: Path):
    source_dir = tmp_path / "source"
    target_dir = tmp_path / "target"
    header = ["Id", "ParamName", "ParamValue"]
    rows = [["1", "MaxRetries", "3"]]
    _write_csv(source_dir, "dbo", "SystemParameter", header, rows)
    _write_csv(target_dir, "dbo", "SystemParameter", header, rows)

    sql = build_table_merge(source_dir, target_dir, _table_desc(), ["ParamName"])
    assert sql is None


# ---------------------------------------------------------------------------
# NULL sentinel + quote doubling
# ---------------------------------------------------------------------------


def test_null_sentinel_becomes_null_literal(tmp_path: Path):
    source_dir = tmp_path / "source"
    target_dir = tmp_path / "target"
    header = ["Id", "ParamName", "ParamValue"]
    _write_csv(source_dir, "dbo", "SystemParameter", header, [])
    _write_csv(
        target_dir, "dbo", "SystemParameter", header,
        [["1", "FeatureFlag", "__NULL__"]],
    )

    sql = build_table_merge(source_dir, target_dir, _table_desc(), ["ParamName"])

    assert sql is not None
    assert "NULL" in sql
    assert "__NULL__" not in sql


def test_single_quote_is_doubled(tmp_path: Path):
    source_dir = tmp_path / "source"
    target_dir = tmp_path / "target"
    header = ["Id", "ParamName", "ParamValue"]
    _write_csv(source_dir, "dbo", "SystemParameter", header, [])
    _write_csv(
        target_dir, "dbo", "SystemParameter", header,
        [["1", "Greeting", "O'Brien's value"]],
    )

    sql = build_table_merge(source_dir, target_dir, _table_desc(), ["ParamName"])

    assert sql is not None
    assert "O''Brien''s value" in sql


# ---------------------------------------------------------------------------
# Identity column wrapping
# ---------------------------------------------------------------------------


def test_identity_column_wraps_identity_insert(tmp_path: Path):
    source_dir = tmp_path / "source"
    target_dir = tmp_path / "target"
    header = ["Id", "ParamName", "ParamValue"]
    _write_csv(source_dir, "dbo", "SystemParameter", header, [])
    _write_csv(
        target_dir, "dbo", "SystemParameter", header,
        [["1", "MaxRetries", "5"]],
    )

    sql = build_table_merge(
        source_dir, target_dir, _table_desc(identity_col="Id"), ["ParamName"]
    )

    assert sql is not None
    assert sql.startswith("SET IDENTITY_INSERT [dbo].[SystemParameter] ON;")
    assert sql.rstrip().endswith("SET IDENTITY_INSERT [dbo].[SystemParameter] OFF;\nGO")


def test_no_identity_column_no_wrapping(tmp_path: Path):
    source_dir = tmp_path / "source"
    target_dir = tmp_path / "target"
    header = ["Id", "ParamName", "ParamValue"]
    _write_csv(source_dir, "dbo", "SystemParameter", header, [])
    _write_csv(
        target_dir, "dbo", "SystemParameter", header,
        [["1", "MaxRetries", "5"]],
    )

    sql = build_table_merge(source_dir, target_dir, _table_desc(), ["ParamName"])

    assert sql is not None
    assert "IDENTITY_INSERT" not in sql


# ---------------------------------------------------------------------------
# Missing key_columns -> error
# ---------------------------------------------------------------------------


def test_missing_key_columns_raises(tmp_path: Path):
    source_dir = tmp_path / "source"
    target_dir = tmp_path / "target"

    with pytest.raises(DataSyncError):
        build_table_merge(source_dir, target_dir, _table_desc(), [])


def test_key_column_not_in_table_raises(tmp_path: Path):
    source_dir = tmp_path / "source"
    target_dir = tmp_path / "target"

    with pytest.raises(DataSyncError):
        build_table_merge(source_dir, target_dir, _table_desc(), ["NoSuchColumn"])
