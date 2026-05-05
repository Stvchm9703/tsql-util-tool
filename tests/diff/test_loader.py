from pathlib import Path

from tsql_util.diff.loader import load_description_set


def test_load_returns_description_set(tmp_path):
    """An empty description dir produces an empty DescriptionSet without error."""
    ds = load_description_set(tmp_path)
    assert ds.meta is None
    assert ds.tables == {}
    assert ds.views == {}


def test_load_tables_from_p1_output(tmp_path):
    from tsql_util.describe import writer
    from tsql_util.schema import Column, TableDescription

    t = TableDescription(
        schema="dbo",
        name="Foo",
        columns=[Column(name="Id", data_type="INT", nullable=False)],
    )
    writer.write_table(t, tmp_path, source_path=Path("x.sql"), parsed_at="2024-01-01T00:00:00Z")

    ds = load_description_set(tmp_path)
    assert "dbo.Foo" in ds.tables
    assert ds.tables["dbo.Foo"].name == "Foo"


def test_load_views(tmp_path):
    from tsql_util.describe import writer
    from tsql_util.schema import ViewDescription

    v = ViewDescription(
        schema="dbo", name="V1", body="CREATE VIEW dbo.V1 AS SELECT 1 AS x"
    )
    writer.write_view(v, tmp_path, source_path=Path("x.sql"), parsed_at="2024-01-01T00:00:00Z")

    ds = load_description_set(tmp_path)
    assert "dbo.V1" in ds.views


def test_load_indexes(tmp_path):
    from tsql_util.describe import writer
    from tsql_util.schema import IndexColumn, IndexDescription

    idx = IndexDescription(
        schema="dbo", table="T", name="IX_1", unique=False, clustered=False,
        columns=[IndexColumn(name="Id", direction="ASC")],
    )
    writer.write_index(idx, tmp_path, source_path=Path("x.sql"), parsed_at="2024-01-01T00:00:00Z")

    ds = load_description_set(tmp_path)
    assert any("IX_1" in k for k in ds.indexes)


def test_load_synonyms(tmp_path):
    from tsql_util.describe import writer
    from tsql_util.schema import SynonymDescription

    s = SynonymDescription(schema="dbo", name="Syn1", target_schema="dbo", target_name="T1")
    writer.write_synonym(s, tmp_path, source_path=Path("x.sql"), parsed_at="2024-01-01T00:00:00Z")

    ds = load_description_set(tmp_path)
    assert "dbo.Syn1" in ds.synonyms


def test_load_meta(tmp_path):
    from tsql_util.describe import writer
    from tsql_util.schema import DatabaseMeta

    meta = DatabaseMeta(name="TestDb")
    writer.write_meta(meta, tmp_path)

    ds = load_description_set(tmp_path)
    assert ds.meta is not None
    assert ds.meta.name == "TestDb"


def test_load_types(tmp_path):
    from tsql_util.describe import writer
    from tsql_util.schema import AliasTypeDescription

    a = AliasTypeDescription(
        schema="dbo", name="Phone", base_type="NVARCHAR(20)", nullable=True, kind="alias"
    )
    writer.write_alias_type(a, tmp_path, source_path=Path("x.sql"), parsed_at="2024-01-01T00:00:00Z")

    ds = load_description_set(tmp_path)
    assert "dbo.Phone" in ds.types
