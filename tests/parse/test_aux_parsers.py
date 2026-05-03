from pathlib import Path

from tsql_util.parse.index_parser import parse_index
from tsql_util.parse.sql_loader import read_sql_file
from tsql_util.parse.sqlglot_facade import parse_statements
from tsql_util.parse.synonym_parser import parse_synonym
from tsql_util.parse.type_parser import parse_type
from tsql_util.schema import AliasTypeDescription, TableTypeDescription

DDL = Path(__file__).parent.parent / "fixtures" / "ddl"


def test_unique_nonclustered_filtered_index():
    stmt = parse_statements(read_sql_file(DDL / "indexes" / "IX_Users_Email.sql"))[0]
    idx = parse_index(stmt)
    assert idx.name == "IX_Users_Email"
    assert idx.unique is True
    assert idx.clustered is False
    assert idx.schema == "dbo"
    assert idx.table == "Users"
    assert len(idx.columns) == 1
    assert idx.columns[0].name == "Email"
    assert idx.columns[0].direction == "ASC"
    assert idx.filter is not None
    assert "IS NOT NULL" in idx.filter.upper()
    assert "dbo.Users" in idx.dependencies_references


def test_alias_type_from_base_type():
    stmt = parse_statements(read_sql_file(DDL / "types" / "EmailType.sql"))[0]
    t = parse_type(stmt)
    assert isinstance(t, AliasTypeDescription)
    assert t.schema == "dbo"
    assert t.name == "EmailType"
    assert "NVARCHAR" in t.base_type.upper()
    assert "255" in t.base_type
    assert t.nullable is False
    assert t.kind == "alias"


def test_tvp_table_type_with_lowercase_and_GO():
    raw = read_sql_file(DDL / "types" / "tvp_CashCountDetails.sql")
    stmts = parse_statements(raw)
    assert len(stmts) >= 1, "GO splitter must yield at least one parsed batch"
    stmt = stmts[0]
    t = parse_type(stmt)
    assert isinstance(t, TableTypeDescription)
    assert t.schema == "dbo"  # default; the source has no schema prefix
    assert t.name == "tvp_CashCountDetails"
    assert t.kind == "table"
    col_names = [c.name for c in t.columns]
    assert col_names[:3] == ["DeviceId", "CenterCode", "CashCountId"]
    denom = next(c for c in t.columns if c.name == "Denomination")
    assert "NUMERIC" in denom.data_type.upper() or "DECIMAL" in denom.data_type.upper()
    assert denom.nullable is False
    modified_by = next(c for c in t.columns if c.name == "ModifiedBy")
    assert modified_by.nullable is True  # no NOT NULL → nullable
    record_status = next(c for c in t.columns if c.name == "RecordStatus")
    assert "CHAR" in record_status.data_type.upper()
    assert record_status.nullable is False


def test_synonym_target_and_deps():
    stmt = parse_statements(read_sql_file(DDL / "synonyms" / "UsersSyn.sql"))[0]
    s = parse_synonym(stmt)
    assert s.schema == "dbo"
    assert s.name == "UsersSyn"
    assert s.target_schema == "dbo"
    assert s.target_name == "Users"
    assert "dbo.Users" in s.dependencies_references
