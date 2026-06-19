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
    writer.write_alias_type(
        a, tmp_path, source_path=Path("x.sql"), parsed_at="2024-01-01T00:00:00Z"
    )

    ds = load_description_set(tmp_path)
    assert "dbo.Phone" in ds.types


# ── Error-surface tests ──────────────────────────────────────────────────────

def test_corrupt_toml_recorded_in_errors(tmp_path):
    """A TOML file with illegal characters is recorded in ds.errors, not silently dropped."""
    from tsql_util.describe import layout, writer
    from tsql_util.schema import Column, TableDescription

    # Write one valid table so we confirm partial loading still works
    t = TableDescription(
        schema="dbo",
        name="GoodTable",
        columns=[Column(name="Id", data_type="INT", nullable=False)],
    )
    writer.write_table(t, tmp_path, source_path=Path("good.sql"), parsed_at="2024-01-01T00:00:00Z")

    # Inject a corrupt TOML into the procedures sub-directory
    proc_dir = tmp_path / layout.PROCEDURES_DIR
    proc_dir.mkdir(parents=True, exist_ok=True)
    corrupt_file = proc_dir / "corrupt_proc.toml"
    # A raw carriage return (\r) mid-key is illegal TOML — mirrors the real-world SIT failure
    corrupt_file.write_bytes(b"schema = \"dbo\"\r\nname = \"Bad\x00Proc\"\r\nbody = \"\"\r\n")

    ds = load_description_set(tmp_path)

    # The valid table must still be loaded
    assert "dbo.GoodTable" in ds.tables

    # The corrupt file must appear in errors
    assert ds.has_errors, "Expected has_errors=True after a parse failure"
    assert len(ds.errors) == 1

    failed_path, reason = ds.errors[0]
    assert failed_path == corrupt_file
    # reason must be a non-empty string (the repr of the exception)
    assert isinstance(reason, str)
    assert reason  # not empty


def test_multiple_corrupt_files_all_recorded(tmp_path):
    """Every corrupt file is recorded; loading continues for remaining files."""
    from tsql_util.describe import layout

    proc_dir = tmp_path / layout.PROCEDURES_DIR
    proc_dir.mkdir(parents=True, exist_ok=True)

    bad1 = proc_dir / "bad1.toml"
    bad2 = proc_dir / "bad2.toml"
    # Clearly malformed TOML
    bad1.write_text("this is [not valid toml because = missing quote\n", encoding="utf-8")
    bad2.write_text("key = \n", encoding="utf-8")

    ds = load_description_set(tmp_path)

    assert ds.has_errors
    assert len(ds.errors) == 2

    failed_paths = {p for p, _ in ds.errors}
    assert bad1 in failed_paths
    assert bad2 in failed_paths


def test_no_errors_on_clean_load(tmp_path):
    """When all files parse successfully, errors is empty and has_errors is False."""
    from tsql_util.describe import writer
    from tsql_util.schema import ViewDescription

    v = ViewDescription(schema="dbo", name="CleanView", body="SELECT 1")
    writer.write_view(v, tmp_path, source_path=Path("v.sql"), parsed_at="2024-01-01T00:00:00Z")

    ds = load_description_set(tmp_path)

    assert not ds.has_errors
    assert ds.errors == []


def test_corrupt_procedure_does_not_cause_phantom_drop(tmp_path):
    """
    Regression: a proc that exists in SIT but fails to parse must NOT look like
    a deletion from the diff engine's perspective.

    The diff engine compares SOURCE.procedures vs TARGET.procedures.
    If TARGET.procedures is missing a proc because its TOML failed silently,
    the diff would classify it as 'dropped' and emit a bare DROP statement.

    The fix: ds.errors exposes the failure so the caller can abort / warn
    before the diff comparison runs. This test verifies the mechanism.
    """
    from tsql_util.describe import layout

    proc_dir = tmp_path / layout.PROCEDURES_DIR
    proc_dir.mkdir(parents=True, exist_ok=True)

    # A proc that exists but whose TOML cannot be parsed
    corrupt = proc_dir / "usp_CreateMembership.toml"
    corrupt.write_bytes(b"schema = \"dbo\"\nname = \"usp_CreateMembership\"\nbody = \"\x00\"\n")

    ds = load_description_set(tmp_path)

    # The proc is NOT in ds.procedures (could not be parsed)
    assert "dbo.usp_CreateMembership" not in ds.procedures

    # BUT the failure is surfaced — caller can detect and avoid a phantom DROP
    assert ds.has_errors
    assert any(p.name == "usp_CreateMembership.toml" for p, _ in ds.errors)
