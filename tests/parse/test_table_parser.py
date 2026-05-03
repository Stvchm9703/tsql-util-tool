from pathlib import Path

from tsql_util.parse.sql_loader import read_sql_file
from tsql_util.parse.sqlglot_facade import parse_statements
from tsql_util.parse.table_parser import parse_table
from tsql_util.schema import ConstraintType

FIXTURES = Path(__file__).parent.parent / "fixtures" / "ddl" / "tables"


def test_parse_users_table_columns():
    stmt = parse_statements(read_sql_file(FIXTURES / "Users.sql"))[0]
    t = parse_table(stmt)
    assert t.schema == "dbo"
    assert t.name == "Users"
    assert [c.name for c in t.columns] == ["Id", "Email", "CreatedAt"]


def test_parse_users_identity_and_nullable():
    stmt = parse_statements(read_sql_file(FIXTURES / "Users.sql"))[0]
    t = parse_table(stmt)
    id_col = next(c for c in t.columns if c.name == "Id")
    assert id_col.nullable is False
    assert id_col.identity is not None
    assert id_col.identity.seed == 1
    assert id_col.identity.increment == 1


def test_parse_users_primary_key_clustered():
    stmt = parse_statements(read_sql_file(FIXTURES / "Users.sql"))[0]
    t = parse_table(stmt)
    pk = next(c for c in t.constraints if c.type == ConstraintType.PRIMARY_KEY)
    assert pk.name == "PK_Users"
    assert pk.columns == ["Id"]
    assert pk.clustered is True


def test_parse_users_unique_constraint():
    stmt = parse_statements(read_sql_file(FIXTURES / "Users.sql"))[0]
    t = parse_table(stmt)
    uq = next(c for c in t.constraints if c.type == ConstraintType.UNIQUE)
    assert uq.name == "UQ_Users_Email"
    assert uq.columns == ["Email"]


def test_parse_orders_foreign_key_with_actions():
    stmt = parse_statements(read_sql_file(FIXTURES / "Orders.sql"))[0]
    t = parse_table(stmt)
    fk = next(c for c in t.constraints if c.type == ConstraintType.FOREIGN_KEY)
    assert fk.name == "FK_Orders_Users"
    assert fk.columns == ["UserId"]
    assert fk.fk is not None
    assert fk.fk.ref_schema == "dbo"
    assert fk.fk.ref_table == "Users"
    assert fk.fk.ref_columns == ["Id"]
    assert fk.fk.on_delete == "NO ACTION"
    assert fk.fk.on_update == "NO ACTION"


def test_parse_orders_dependencies_include_referenced_table():
    stmt = parse_statements(read_sql_file(FIXTURES / "Orders.sql"))[0]
    t = parse_table(stmt)
    assert "dbo.Users" in t.dependencies_references


def test_parse_users_dependencies_empty():
    stmt = parse_statements(read_sql_file(FIXTURES / "Users.sql"))[0]
    t = parse_table(stmt)
    assert t.dependencies_references == []
