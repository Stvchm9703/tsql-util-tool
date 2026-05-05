import sqlglot.expressions as exp

from tsql_util.parse.sqlglot_facade import parse_statements, split_batches


def test_parse_returns_create_table_node():
    sql = "CREATE TABLE dbo.Users (Id INT NOT NULL);"
    stmts = parse_statements(sql)
    assert len(stmts) == 1
    assert isinstance(stmts[0], exp.Create)
    assert stmts[0].kind == "TABLE"


def test_parse_handles_GO_batch_separator():
    sql = """
    create table dbo.A (Id int not null);
    GO
    create table dbo.B (Id int not null);
    go
    """
    stmts = parse_statements(sql)
    assert len(stmts) == 2
    assert all(isinstance(s, exp.Create) for s in stmts)
    table_names = {s.this.this.name for s in stmts}
    assert table_names == {"A", "B"}


def test_parse_handles_lowercase_keywords():
    sql = "create table dbo.A (Id int not null);"
    stmts = parse_statements(sql)
    assert len(stmts) == 1


def test_split_batches_splits_on_line_anchored_GO():
    sql = "select 'ago' as x;\nGO\nselect 1;"
    parts = split_batches(sql)
    assert len(parts) == 2
    assert "ago" in parts[0]
    assert "select 1" in parts[1]
