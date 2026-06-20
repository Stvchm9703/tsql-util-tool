"""Tests for migration.py: parsing, checksums, rendering."""

from __future__ import annotations

from pathlib import Path

import pytest

from tsql_util.migrate.migration import (
    checksum_of,
    parse_migration_file,
    render_blank,
    render_with_up,
    split_sections,
)

# ---------------------------------------------------------------------------
# split_sections
# ---------------------------------------------------------------------------


def test_split_sections_basic():
    text = """\
-- migrate:up
CREATE TABLE dbo.Users (id INT);
GO

-- migrate:down
DROP TABLE dbo.Users;
GO
"""
    up, down = split_sections(text)
    assert "CREATE TABLE dbo.Users" in up
    assert "GO" in up
    assert "DROP TABLE dbo.Users" in down


def test_split_sections_go_inside_body():
    text = """\
-- migrate:up
CREATE TABLE dbo.A (id INT);
GO
CREATE TABLE dbo.B (id INT);
GO

-- migrate:down
DROP TABLE dbo.B;
GO
DROP TABLE dbo.A;
GO
"""
    up, down = split_sections(text)
    assert up.count("GO") == 2
    assert down.count("GO") == 2


def test_split_sections_missing_down():
    text = """\
-- migrate:up
CREATE TABLE dbo.C (id INT);
"""
    up, down = split_sections(text)
    assert "CREATE TABLE dbo.C" in up
    assert down == ""


def test_split_sections_ignores_text_before_markers():
    text = """\
This line is ignored.
Also ignored.
-- migrate:up
SELECT 1;
-- migrate:down
SELECT 2;
"""
    up, down = split_sections(text)
    assert up == "SELECT 1;"
    assert down == "SELECT 2;"


def test_split_sections_case_insensitive():
    text = "-- MIGRATE:UP\nSELECT 1;\n-- MIGRATE:DOWN\nSELECT 2;"
    up, down = split_sections(text)
    assert up == "SELECT 1;"
    assert down == "SELECT 2;"


def test_split_sections_flexible_whitespace():
    text = "--  migrate:up  \nSELECT 1;\n--\tmigrate:down\t\nSELECT 2;"
    up, down = split_sections(text)
    assert up == "SELECT 1;"
    assert down == "SELECT 2;"


# ---------------------------------------------------------------------------
# checksum_of
# ---------------------------------------------------------------------------


def test_checksum_of_stability():
    sql = "CREATE TABLE dbo.Users (id INT);"
    assert checksum_of(sql) == checksum_of(sql)


def test_checksum_of_is_hex_string():
    result = checksum_of("SELECT 1;")
    assert len(result) == 64
    assert all(c in "0123456789abcdef" for c in result)


def test_checksum_of_difference():
    assert checksum_of("SELECT 1;") != checksum_of("SELECT 2;")


# ---------------------------------------------------------------------------
# parse_migration_file
# ---------------------------------------------------------------------------


def test_parse_migration_file(tmp_path: Path):
    content = "-- migrate:up\nCREATE TABLE dbo.X (id INT);\n-- migrate:down\nDROP TABLE dbo.X;\n"
    path = tmp_path / "20260620_143022_create_x.sql"
    path.write_text(content, encoding="utf-8")
    m = parse_migration_file(path)
    assert m.version == "20260620_143022"
    assert m.name == "create_x"
    assert "CREATE TABLE dbo.X" in m.up_sql
    assert "DROP TABLE dbo.X" in m.down_sql
    assert m.path == path


def test_parse_migration_file_bad_filename(tmp_path: Path):
    path = tmp_path / "bad_name.sql"
    path.write_text("-- migrate:up\nSELECT 1;", encoding="utf-8")
    with pytest.raises(ValueError, match="bad_name.sql"):
        parse_migration_file(path)


def test_migration_checksum_property(tmp_path: Path):
    up_sql = "CREATE TABLE dbo.Y (id INT);"
    content = f"-- migrate:up\n{up_sql}\n-- migrate:down\nDROP TABLE dbo.Y;\n"
    path = tmp_path / "20260620_143022_create_y.sql"
    path.write_text(content, encoding="utf-8")
    m = parse_migration_file(path)
    assert m.checksum == checksum_of(up_sql)


# ---------------------------------------------------------------------------
# render_blank / render_with_up
# ---------------------------------------------------------------------------


def test_render_blank_contains_both_markers():
    result = render_blank("add_users")
    assert "-- migrate:up" in result
    assert "-- migrate:down" in result


def test_render_with_up_contains_both_markers():
    result = render_with_up("add_users", "CREATE TABLE dbo.Z (id INT);")
    assert "-- migrate:up" in result
    assert "-- migrate:down" in result


def test_render_with_up_contains_up_sql():
    up_sql = "CREATE TABLE dbo.Z (id INT);"
    result = render_with_up("add_users", up_sql)
    assert up_sql in result


def test_render_with_up_has_todo_note():
    result = render_with_up("add_users", "SELECT 1;")
    assert "TODO" in result
