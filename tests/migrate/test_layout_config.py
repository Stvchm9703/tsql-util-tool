"""Tests for layout utilities and config round-trip."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from tsql_util.migrate import layout
from tsql_util.migrate.config import MigrateConfig, read_config, write_config

# ---------------------------------------------------------------------------
# layout.make_version
# ---------------------------------------------------------------------------


def test_make_version_format():
    now = datetime(2026, 6, 20, 14, 30, 22, tzinfo=UTC)
    assert layout.make_version(now) == "20260620_143022"


def test_make_version_default_is_utc_string():
    v = layout.make_version()
    assert len(v) == 15
    assert v[8] == "_"
    # digits only, except the underscore
    digits = v.replace("_", "")
    assert digits.isdigit()


# ---------------------------------------------------------------------------
# layout.slugify
# ---------------------------------------------------------------------------


def test_slugify_lowercase():
    assert layout.slugify("AddUsers") == "addusers"


def test_slugify_non_alnum_to_underscore():
    assert layout.slugify("add users!") == "add_users"


def test_slugify_collapse_underscores():
    assert layout.slugify("add  users") == "add_users"


def test_slugify_strip_underscores():
    assert layout.slugify("  add users  ") == "add_users"


def test_slugify_empty_fallback():
    assert layout.slugify("") == "migration"


def test_slugify_only_special_chars_fallback():
    assert layout.slugify("!!!") == "migration"


# ---------------------------------------------------------------------------
# layout.make_filename / parse_filename round-trip
# ---------------------------------------------------------------------------


def test_make_filename():
    fn = layout.make_filename("20260620_143022", "add users")
    assert fn == "20260620_143022_add_users.sql"


def test_parse_filename_valid():
    result = layout.parse_filename("20260620_143022_add_users.sql")
    assert result == ("20260620_143022", "add_users")


def test_parse_filename_roundtrip():
    version = "20260620_143022"
    name = "create_accounts_table"
    filename = layout.make_filename(version, name)
    parsed = layout.parse_filename(filename)
    assert parsed == (version, name)


def test_parse_filename_rejects_no_version():
    assert layout.parse_filename("add_users.sql") is None


def test_parse_filename_rejects_wrong_extension():
    assert layout.parse_filename("20260620_143022_add_users.txt") is None


def test_parse_filename_rejects_bad_version():
    assert layout.parse_filename("2026_add_users.sql") is None


# ---------------------------------------------------------------------------
# config write → read round-trip
# ---------------------------------------------------------------------------


def test_write_read_default_config(tmp_path: Path):
    cfg = MigrateConfig()
    write_config(cfg, tmp_path)
    assert (tmp_path / "migrate.toml").exists()
    loaded = read_config(tmp_path)
    assert loaded.migrations_dir == cfg.migrations_dir
    assert loaded.schema_file == cfg.schema_file
    assert loaded.tracking_schema == cfg.tracking_schema
    assert loaded.tracking_table == cfg.tracking_table


def test_write_read_custom_config(tmp_path: Path):
    cfg = MigrateConfig(
        migrations_dir="db/migrations",
        schema_file="db/schema.sql",
        tracking_schema="myschema",
        tracking_table="_applied",
    )
    write_config(cfg, tmp_path)
    loaded = read_config(tmp_path)
    assert loaded.migrations_dir == "db/migrations"
    assert loaded.schema_file == "db/schema.sql"
    assert loaded.tracking_schema == "myschema"
    assert loaded.tracking_table == "_applied"


def test_config_path_location(tmp_path: Path):
    cfg = MigrateConfig()
    returned_path = write_config(cfg, tmp_path)
    assert returned_path == tmp_path / "migrate.toml"
