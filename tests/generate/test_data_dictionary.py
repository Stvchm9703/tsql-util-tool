"""Tests for the Markdown data-dictionary emitter."""

from __future__ import annotations

from tsql_util.diff.loader import DescriptionSet
from tsql_util.generate import emit_data_dictionary
from tsql_util.schema import (
    Column,
    DatabaseMeta,
    FunctionDescription,
    ProcedureDescription,
    TableDescription,
    ViewDescription,
)


def _make_ds() -> DescriptionSet:
    """Build a small in-memory DescriptionSet for testing."""
    ds = DescriptionSet()
    ds.meta = DatabaseMeta(name="TestDB")

    # Table with 2 columns: one nullable with a default, one NOT NULL
    t = TableDescription(schema="dbo", name="Users")
    t.columns = [
        Column(name="Id", data_type="INT", nullable=False, default=None),
        Column(name="Email", data_type="NVARCHAR(255)", nullable=True, default="N''"),
    ]
    ds.tables["dbo.Users"] = t

    # Second table (for ordering verification)
    t2 = TableDescription(schema="dbo", name="Accounts")
    t2.columns = [
        Column(name="AccountId", data_type="BIGINT", nullable=False),
    ]
    ds.tables["dbo.Accounts"] = t2

    # View
    v = ViewDescription(schema="dbo", name="ActiveUsers", body="SELECT * FROM dbo.Users")
    ds.views["dbo.ActiveUsers"] = v

    # Procedure
    p = ProcedureDescription(schema="dbo", name="usp_GetUser", body="SELECT 1")
    ds.procedures["dbo.usp_GetUser"] = p

    # Function
    f = FunctionDescription(schema="dbo", name="fn_GetCount", body="RETURN 1", return_type="INT")
    ds.functions["dbo.fn_GetCount"] = f

    return ds


class TestEmitDataDictionary:
    def test_top_heading_uses_database_name(self):
        ds = _make_ds()
        md = emit_data_dictionary(ds)
        assert md.startswith("# TestDB")

    def test_default_heading_when_no_meta(self):
        ds = DescriptionSet()
        md = emit_data_dictionary(ds)
        assert md.startswith("# Database")

    def test_tables_section_heading(self):
        ds = _make_ds()
        md = emit_data_dictionary(ds)
        assert "## Tables" in md

    def test_table_subheading(self):
        ds = _make_ds()
        md = emit_data_dictionary(ds)
        assert "### dbo.Users" in md
        assert "### dbo.Accounts" in md

    def test_column_table_header_present(self):
        ds = _make_ds()
        md = emit_data_dictionary(ds)
        assert "| Column | Type | Nullable | Default |" in md

    def test_column_separator_row_present(self):
        ds = _make_ds()
        md = emit_data_dictionary(ds)
        assert "| --- | --- | --- | --- |" in md

    def test_column_row_not_null(self):
        ds = _make_ds()
        md = emit_data_dictionary(ds)
        # Id is NOT NULL
        assert "| Id | INT | NO |" in md

    def test_column_row_nullable(self):
        ds = _make_ds()
        md = emit_data_dictionary(ds)
        # Email is nullable with a default
        assert "| Email | NVARCHAR(255) | YES | N'' |" in md

    def test_table_ordering_is_alphabetical(self):
        ds = _make_ds()
        md = emit_data_dictionary(ds)
        idx_accounts = md.index("### dbo.Accounts")
        idx_users = md.index("### dbo.Users")
        assert idx_accounts < idx_users, "Accounts should appear before Users (alphabetical)"

    def test_views_section(self):
        ds = _make_ds()
        md = emit_data_dictionary(ds)
        assert "## Views" in md
        assert "dbo.ActiveUsers" in md

    def test_procedures_section(self):
        ds = _make_ds()
        md = emit_data_dictionary(ds)
        assert "## Stored Procedures" in md
        assert "dbo.usp_GetUser" in md

    def test_functions_section(self):
        ds = _make_ds()
        md = emit_data_dictionary(ds)
        assert "## Functions" in md
        assert "dbo.fn_GetCount" in md

    def test_deterministic_output(self):
        """Same input always produces identical output."""
        ds = _make_ds()
        first = emit_data_dictionary(ds)
        second = emit_data_dictionary(ds)
        assert first == second

    def test_empty_description_set(self):
        """An empty DescriptionSet produces valid (minimal) Markdown."""
        ds = DescriptionSet()
        md = emit_data_dictionary(ds)
        assert isinstance(md, str)
        assert len(md) > 0

    def test_no_tables_skips_table_rows(self):
        ds = DescriptionSet()
        ds.meta = DatabaseMeta(name="EmptyDB")
        md = emit_data_dictionary(ds)
        # Tables section may still appear but no table headings
        assert "### " not in md

    def test_default_column_default_is_dash(self):
        """Columns with no default render a dash in the Default column."""
        ds = DescriptionSet()
        t = TableDescription(schema="dbo", name="T1")
        t.columns = [Column(name="Col1", data_type="INT", nullable=False, default=None)]
        ds.tables["dbo.T1"] = t
        md = emit_data_dictionary(ds)
        assert "| Col1 | INT | NO | - |" in md
