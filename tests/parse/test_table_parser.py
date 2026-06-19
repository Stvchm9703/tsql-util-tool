from pathlib import Path

from tsql_util.parse.sql_loader import read_sql_file
from tsql_util.parse.sqlglot_facade import parse_statements
from tsql_util.parse.table_parser import parse_table, prepare_table_sql
from tsql_util.prisma import build_prisma_schema, emit_prisma
from tsql_util.schema import ConstraintType

FIXTURES = Path(__file__).parent.parent / "fixtures" / "ddl" / "tables"


def _parse_table_sql(sql: str):
    prepared, clustered = prepare_table_sql(sql)
    stmt = parse_statements(prepared)[0]
    return parse_table(stmt, clustered_by_column=clustered)


def test_inline_primary_key_clustered_parses_and_captures_clustered():
    # sqlglot's tsql dialect rejects column-level `primary key clustered`; the
    # prepare step strips the qualifier and records it so the table is not skipped.
    sql = (
        "create table T (\n"
        "    Id int identity\n"
        "        constraint PK_T\n"
        "            primary key clustered,\n"
        "    Name nvarchar(50) not null\n"
        ")"
    )
    t = _parse_table_sql(sql)
    pk = next(c for c in t.constraints if c.type == ConstraintType.PRIMARY_KEY)
    assert pk.name == "PK_T"
    assert pk.columns == ["Id"]
    assert pk.clustered is True
    id_col = next(c for c in t.columns if c.name == "Id")
    assert id_col.is_clustered is True
    assert id_col.nullable is False  # PK columns are implicitly NOT NULL


def test_inline_unique_nonclustered_parses_and_captures_nonclustered():
    sql = (
        "create table T (\n"
        "    Id int identity,\n"
        "    Code nvarchar(50) not null\n"
        "        constraint UQ_T_Code\n"
        "            unique nonclustered\n"
        ")"
    )
    t = _parse_table_sql(sql)
    uq = next(c for c in t.constraints if c.type == ConstraintType.UNIQUE)
    assert uq.name == "UQ_T_Code"
    assert uq.columns == ["Code"]
    assert uq.clustered is False
    code_col = next(c for c in t.columns if c.name == "Code")
    assert code_col.is_clustered is False


def test_table_level_clustered_constraint_left_untouched():
    # `... PRIMARY KEY CLUSTERED (Id)` is followed by "(" and must NOT be stripped.
    sql = "create table T (Id int, constraint PK_T primary key clustered (Id))"
    prepared, clustered = prepare_table_sql(sql)
    assert "CLUSTERED (Id)" in prepared or "clustered (Id)" in prepared
    assert clustered == {}
    t = parse_table(parse_statements(prepared)[0], clustered_by_column=clustered)
    pk = next(c for c in t.constraints if c.type == ConstraintType.PRIMARY_KEY)
    assert pk.clustered is True
    assert pk.columns == ["Id"]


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


def test_bare_identity_no_parens_sets_identity_and_not_null():
    # `int identity` (bare, no parentheses) must be parsed as Identity(seed=1, increment=1)
    # and the column must be implicitly NOT NULL.
    sql = "create table T (Id int identity, X nvarchar(50) not null)"
    t = _parse_table_sql(sql)
    id_col = next(c for c in t.columns if c.name == "Id")
    assert id_col.identity is not None, "bare IDENTITY should set identity"
    assert id_col.identity.seed == 1
    assert id_col.identity.increment == 1
    assert id_col.nullable is False, "identity columns are implicitly NOT NULL"


def test_bare_identity_pk_emits_autoincrement_in_prisma():
    # End-to-end: parse a table with bare `identity` PK, then confirm the
    # Prisma emitter produces @default(autoincrement()) for that field.
    sql = (
        "create table T ("
        "Id int identity constraint PK_T primary key clustered, "
        "X int"
        ")"
    )
    t = _parse_table_sql(sql)
    schema = build_prisma_schema([t], [], [], [])
    output = emit_prisma(schema)
    assert "@default(autoincrement())" in output, (
        f"Expected @default(autoincrement()) in emitted Prisma schema:\n{output}"
    )
