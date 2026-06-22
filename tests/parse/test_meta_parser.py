from datetime import UTC, datetime

import sqlglot

from tsql_util.parse.meta_parser import build_meta
from tsql_util.schema import DatabaseMeta


def test_build_meta_with_no_ddl_uses_defaults_and_db_name():
    m = build_meta(db_name="MyDb", create_database_sql=None)
    assert isinstance(m, DatabaseMeta)
    assert m.name == "MyDb"
    assert m.tool is not None
    assert m.tool.source == "parse"
    assert m.tool.schema_version == 2
    assert m.tool.sqlglot_version == sqlglot.__version__
    # backup_time must be a parseable ISO 8601 timestamp ending in Z (UTC).
    parsed = datetime.fromisoformat(m.tool.backup_time.replace("Z", "+00:00"))
    assert parsed.tzinfo is not None
    # Should be very recent (last 5 seconds).
    age = (datetime.now(UTC) - parsed).total_seconds()
    assert 0 <= age < 5


def test_build_meta_extracts_db_from_create_database_when_present():
    sql = "CREATE DATABASE MyDb;"
    m = build_meta(db_name="fallback", create_database_sql=sql)
    # CREATE DATABASE wins over fallback.
    assert m.name == "MyDb"


def test_build_meta_falls_back_to_db_name_when_create_database_unparseable():
    # Pass something sqlglot's tsql dialect won't parse cleanly; we expect graceful fallback.
    m = build_meta(db_name="OnlyName", create_database_sql="this is not sql ;;")
    assert m.name == "OnlyName"


def test_tool_meta_backup_time_is_iso_with_Z_suffix():
    m = build_meta(db_name="X", create_database_sql=None)
    assert m.tool is not None
    assert m.tool.backup_time.endswith("Z"), f"expected UTC suffix Z, got: {m.tool.backup_time}"
