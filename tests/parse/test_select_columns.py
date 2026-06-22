"""Tests for the regex-based view column extractor (FR-2)."""

from tsql_util.parse.select_columns import extract_view_columns


def test_plain_columns():
    sql = "CREATE VIEW dbo.V AS SELECT a, b, c FROM dbo.T"
    assert extract_view_columns(sql) == ["a", "b", "c"]


def test_expr_as_alias():
    sql = "CREATE VIEW dbo.V AS SELECT t.x AS x_alias, ISNULL(t.y, 0) AS y_alias FROM dbo.T t"
    assert extract_view_columns(sql) == ["x_alias", "y_alias"]


def test_alias_equals_form():
    sql = "CREATE VIEW dbo.V AS SELECT my_alias = t.x, other = ISNULL(t.y, 0) FROM dbo.T t"
    assert extract_view_columns(sql) == ["my_alias", "other"]


def test_bracketed_alias_unwrapped():
    sql = "CREATE VIEW dbo.V AS SELECT t.x AS [Some Name] FROM dbo.T t"
    assert extract_view_columns(sql) == ["Some Name"]


def test_qualified_bare_column_returns_final_identifier():
    sql = "CREATE VIEW dbo.V AS SELECT prsn.email, member.CardNumber FROM dbo.A prsn"
    assert extract_view_columns(sql) == ["email", "CardNumber"]


def test_unaliased_expression_is_skipped():
    """Computed expressions without alias are dropped (caller decides what to do)."""
    sql = "CREATE VIEW dbo.V AS SELECT a, b + c, d FROM dbo.T"
    assert extract_view_columns(sql) == ["a", "d"]


def test_string_literal_with_comma_does_not_split():
    sql = "CREATE VIEW dbo.V AS SELECT 'hello, world' AS greeting, x FROM dbo.T"
    assert extract_view_columns(sql) == ["greeting", "x"]


def test_function_call_with_inner_commas():
    sql = "CREATE VIEW dbo.V AS SELECT ISNULL(a, b) AS ab, COALESCE(c, d, e) AS cde FROM dbo.T"
    assert extract_view_columns(sql) == ["ab", "cde"]


def test_line_comment_is_ignored():
    sql = (
        "CREATE VIEW dbo.V AS\n"
        "SELECT a,\n"
        "-- skip me, please,\n"
        "       b\n"
        "FROM dbo.T"
    )
    assert extract_view_columns(sql) == ["a", "b"]


def test_multiline_case_with_inner_commas():
    sql = (
        "CREATE VIEW dbo.V AS SELECT\n"
        "  CASE WHEN x > 0 THEN 1 WHEN x < 0 THEN -1 ELSE 0 END AS sign_x,\n"
        "  y\n"
        "FROM dbo.T"
    )
    assert extract_view_columns(sql) == ["sign_x", "y"]


def test_table_star_passes_through_literal():
    sql = "CREATE VIEW dbo.V AS SELECT t.* FROM dbo.T t"
    assert extract_view_columns(sql) == ["t.*"]


def test_cte_outer_select_is_used():
    """For WITH … SELECT … the outer SELECT is the one that defines view columns."""
    sql = (
        "CREATE VIEW dbo.V AS\n"
        "WITH cte AS (SELECT a, b, c FROM dbo.T)\n"
        "SELECT cte.a AS aa, cte.b FROM cte"
    )
    assert extract_view_columns(sql) == ["aa", "b"]


def test_returns_empty_for_non_view_text():
    assert extract_view_columns("CREATE TABLE T (a int)") == []


def test_orchestrator_expands_table_star_against_parsed_tables(tmp_path):
    """End-to-end: a view selecting `t.*` resolves against the parsed Table."""
    from pathlib import Path

    from tsql_util.parse.orchestrator import parse_directory

    src = tmp_path / "ddl"
    src.mkdir()
    (src / "Foo.sql").write_text(
        "CREATE TABLE Foo ( a INT NOT NULL, b NVARCHAR(50) NULL, c BIT NOT NULL );",
        encoding="utf-8",
    )
    (src / "vw_FooStar.sql").write_text(
        "CREATE VIEW dbo.vw_FooStar AS SELECT Foo.* FROM dbo.Foo",
        encoding="utf-8",
    )
    out = tmp_path / "out"
    parse_directory(Path(src), Path(out), db_name="T", show_progress=False)
    import tomllib

    desc = tomllib.loads((out / "views" / "dbo.vw_FooStar.toml").read_text())
    assert [c["name"] for c in desc["view"]["columns"]] == ["a", "b", "c"]
