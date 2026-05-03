from pathlib import Path

from tsql_util.parse.sql_loader import discover_sql_files, read_sql_file

FIXTURES = Path(__file__).parent.parent / "fixtures" / "ddl"


def test_discover_finds_sql_files():
    files = discover_sql_files(FIXTURES)
    names = [f.name for f in files]
    assert "Users.sql" in names


def test_read_sql_file_returns_text():
    f = next(f for f in discover_sql_files(FIXTURES) if f.name == "Users.sql")
    content = read_sql_file(f)
    assert "CREATE TABLE" in content
