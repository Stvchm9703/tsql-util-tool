"""Tests for the shared body formatter (FR-1)."""

from tsql_util.parse.body_format import (
    _structural_reindent,
    canonicalize_create,
    clean_routine_body,
    format_body,
    normalize_whitespace,
)


def test_canonicalize_alter_procedure_to_create():
    assert canonicalize_create("ALTER PROCEDURE dbo.usp_Foo AS SELECT 1").startswith(
        "CREATE PROCEDURE dbo.usp_Foo"
    )


def test_canonicalize_create_or_alter_function_to_create():
    assert canonicalize_create("create or alter function dbo.fn_Bar() returns int").startswith(
        "CREATE FUNCTION dbo.fn_Bar"
    )


def test_canonicalize_normalizes_proc_keyword():
    assert canonicalize_create("ALTER PROC dbo.usp_Foo AS SELECT 1").startswith(
        "CREATE PROCEDURE dbo.usp_Foo"
    )


def test_canonicalize_leaves_plain_create_unchanged():
    src = "CREATE VIEW dbo.V1 AS SELECT 1 AS x"
    assert canonicalize_create(src) == src


def test_canonicalize_ignores_non_routine_text():
    src = "SELECT 1"
    assert canonicalize_create(src) == src


def test_clean_routine_body_makes_alter_and_create_equivalent():
    from tsql_util.diff.object_diff import diff_objects
    from tsql_util.schema import ProcedureDescription

    altered = clean_routine_body("ALTER PROCEDURE dbo.P AS\nSELECT 1", pretty=False)
    created = clean_routine_body("CREATE PROCEDURE dbo.P AS\nSELECT 1", pretty=False)
    a = {"dbo.P": ProcedureDescription(schema="dbo", name="P", body=altered)}
    b = {"dbo.P": ProcedureDescription(schema="dbo", name="P", body=created)}
    # Same logic scripted as ALTER vs CREATE must NOT register as a difference.
    assert diff_objects(a, b) == []


def test_normalize_whitespace_replaces_tabs_with_four_spaces():
    src = "SELECT 1\n\tFROM dbo.Foo\n\t\tWHERE x = 1"
    out = normalize_whitespace(src)
    assert "\t" not in out
    assert "    FROM dbo.Foo" in out
    assert "        WHERE x = 1" in out


def test_normalize_whitespace_strips_trailing_whitespace():
    src = "SELECT 1   \nFROM dbo.Foo \t\n"
    out = normalize_whitespace(src)
    for line in out.split("\n"):
        assert line == line.rstrip()


def test_normalize_whitespace_normalizes_line_endings():
    src = "SELECT 1\r\nFROM dbo.Foo\rWHERE x = 1"
    out = normalize_whitespace(src)
    assert "\r" not in out
    assert out.count("\n") == 2


def test_format_body_pretty_succeeds_returns_pretty_sql():
    src = "CREATE VIEW dbo.V AS SELECT a,b FROM dbo.T"
    out = format_body(src, pretty=True)
    # transpile path produces multi-line pretty SQL with no tabs / trailing ws
    assert "\t" not in out
    assert "SELECT" in out.upper()
    for line in out.split("\n"):
        assert line == line.rstrip()


def test_format_body_no_pretty_only_normalizes_whitespace():
    src = "CREATE  VIEW  dbo.V  AS\n\tSELECT 1"
    out = format_body(src, pretty=False)
    assert "\t" not in out
    # opt-out should preserve author structure (no transpile-driven re-layout)
    assert "CREATE  VIEW  dbo.V  AS" in out


def test_structural_reindent_indents_nested_begin_end_blocks():
    src = (
        "BEGIN\n"
        "DECLARE cur CURSOR FOR SELECT Id FROM @T\n"
        "BEGIN TRY\n"
        "FETCH NEXT FROM cur INTO @Id\n"
        "END TRY\n"
        "BEGIN CATCH\n"
        "THROW\n"
        "END CATCH\n"
        "END"
    )
    out = _structural_reindent(src)
    lines = out.split("\n")
    assert lines[0] == "BEGIN"
    assert any(line.startswith("    BEGIN TRY") for line in lines)
    assert any(line.startswith("    BEGIN CATCH") for line in lines)
    assert lines[-1] == "END"


def test_format_body_falls_back_when_transpile_raises(monkeypatch):
    """When sqlglot.transpile raises, format_body must still return normalized output."""
    import tsql_util.parse.body_format as bf

    def boom(*_a, **_kw):
        raise RuntimeError("simulated transpile failure")

    monkeypatch.setattr(bf.sqlglot, "transpile", boom)
    src = "BEGIN\n\tSELECT 1\nEND"
    out = format_body(src, pretty=True)
    assert "\t" not in out
    # structural reindent puts SELECT under BEGIN
    assert "    SELECT 1" in out


def test_structural_reindent_handles_empty_lines():
    src = "BEGIN\n\nSELECT 1\n\nEND"
    out = _structural_reindent(src)
    assert out.split("\n")[0] == "BEGIN"
    assert out.split("\n")[-1] == "END"


def test_format_body_empty_string_returns_empty():
    assert format_body("", pretty=True) == ""
    assert format_body("   \n\t  ", pretty=True) == ""


# --- New tests for blank-line collapsing, CR removal, and idempotency ---


def test_normalize_whitespace_collapses_multiple_blank_lines():
    """Three or more consecutive blank lines should collapse to one blank line."""
    src = "SELECT 1\n\n\n\nFROM dbo.Foo"
    out = normalize_whitespace(src)
    lines = out.split("\n")
    # No more than one consecutive blank line allowed
    for i in range(len(lines) - 1):
        assert not (lines[i] == "" and lines[i + 1] == ""), (
            "Found two consecutive blank lines at positions %d, %d" % (i, i + 1)
        )
    assert "SELECT 1" in out
    assert "FROM dbo.Foo" in out


def test_normalize_whitespace_collapses_two_blank_lines():
    """Two consecutive blank lines should also collapse to a single blank line."""
    src = "BEGIN\n\n\nSELECT 1\nEND"
    out = normalize_whitespace(src)
    assert "\n\n\n" not in out
    assert "BEGIN" in out
    assert "END" in out


def test_normalize_whitespace_strips_leading_and_trailing_blank_lines():
    """Leading and trailing blank lines should be removed."""
    src = "\n\nSELECT 1\nFROM dbo.Foo\n\n"
    out = normalize_whitespace(src)
    assert not out.startswith("\n")
    assert not out.endswith("\n")
    assert out == "SELECT 1\nFROM dbo.Foo"


def test_normalize_whitespace_removes_cr_characters():
    """Carriage-return characters must never appear in the output."""
    src = "SELECT 1\r\nFROM dbo.Foo\rWHERE x = 1"
    out = normalize_whitespace(src)
    assert "\r" not in out


def test_normalize_whitespace_idempotent():
    """Calling normalize_whitespace twice produces the same result as calling it once."""
    src = "SELECT\t1\r\n\n\n\nFROM  dbo.Foo   \r\n"
    once = normalize_whitespace(src)
    twice = normalize_whitespace(once)
    assert once == twice


def test_normalize_whitespace_no_trailing_whitespace_on_any_line():
    """No line in the output should have trailing whitespace."""
    src = "SELECT 1   \r\nFROM dbo.Foo \t\r\n\n\nWHERE x = 1  "
    out = normalize_whitespace(src)
    for line in out.split("\n"):
        assert line == line.rstrip(), "Trailing whitespace found on line: %r" % line
