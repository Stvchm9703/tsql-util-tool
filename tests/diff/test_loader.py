import pytest
from pathlib import Path

from tsql_util.diff.loader import load_description_set


@pytest.fixture()
def desc_dir(tmp_path, integration_desc_dir):
    return integration_desc_dir


def test_load_returns_description_set(tmp_path):
    """An empty description dir produces an empty DescriptionSet without error."""
    ds = load_description_set(tmp_path)
    assert ds.meta is None
    assert ds.tables == {}
    assert ds.views == {}


def test_load_tables_from_p1_output(tmp_path):
    """Loader finds table TOML files written by the parse command."""
    from tsql_util.describe import writer, layout
    from tsql_util.schema import TableDescription, Column

    t = TableDescription(
        schema="dbo",
        name="Foo",
        columns=[Column(name="Id", data_type="INT", nullable=False)],
    )
    writer.write_table(t, tmp_path, source_path=Path("x.sql"), parsed_at="2024-01-01T00:00:00Z")

    ds = load_description_set(tmp_path)
    assert "dbo.Foo" in ds.tables
    assert ds.tables["dbo.Foo"].name == "Foo"
