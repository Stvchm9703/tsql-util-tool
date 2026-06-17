from pathlib import Path

from tsql_util.parse.function_parser import parse_function_text
from tsql_util.parse.orchestrator import _dispatch_batch
from tsql_util.parse.procedure_parser import parse_procedure_text
from tsql_util.parse.sql_loader import read_sql_file
from tsql_util.parse.view_parser import parse_view_text
from tsql_util.schema import (
    FunctionDescription,
    ProcedureDescription,
    TableDescription,
    ViewDescription,
)

DDL = Path(__file__).parent.parent / "fixtures" / "ddl"


def test_dispatch_alter_procedure_routes_to_procedure_parser():
    # `alter procedure` must hit the body-preserving parser, not fall back to sqlglot.
    sql = "alter procedure usp_Foo(@A int) as\nBEGIN\n    SELECT @A\nEND"
    obj = _dispatch_batch(sql)
    assert isinstance(obj, ProcedureDescription)
    assert obj.name == "usp_Foo"
    assert any(p.name == "@A" for p in obj.parameters)


def test_dispatch_alter_function_routes_to_function_parser():
    sql = "alter function fn_Bar(@A int) returns int as\nBEGIN\n    RETURN @A\nEND"
    obj = _dispatch_batch(sql)
    assert isinstance(obj, FunctionDescription)
    assert obj.name == "fn_Bar"


def test_dispatch_alter_view_routes_to_view_parser():
    sql = "alter view vw_Baz as select Id from dbo.SomeTable"
    obj = _dispatch_batch(sql)
    assert isinstance(obj, ViewDescription)
    assert obj.name == "vw_Baz"


def test_dispatch_create_or_alter_procedure_routes_to_procedure_parser():
    sql = "create or alter procedure usp_Qux as\nBEGIN\n    SELECT 1\nEND"
    obj = _dispatch_batch(sql)
    assert isinstance(obj, ProcedureDescription)
    assert obj.name == "usp_Qux"


def test_dispatch_table_with_inline_clustered_pk_not_skipped():
    sql = (
        "create table T (\n"
        "    Id int identity constraint PK_T primary key clustered,\n"
        "    X int\n"
        ")"
    )
    obj = _dispatch_batch(sql)
    assert isinstance(obj, TableDescription)
    pk = next(c for c in obj.constraints if c.name == "PK_T")
    assert pk.clustered is True


def test_view_preserves_body_and_extracts_deps():
    raw = read_sql_file(DDL / "views" / "ActiveUsers.sql")
    v = parse_view_text(raw)
    assert v.schema == "dbo"
    assert v.name == "ActiveUsers"
    assert "SELECT" in v.body.upper()
    assert "dbo.Users" in v.body
    assert "dbo.Users" in v.dependencies_references


def test_procedure_preserves_body_with_params():
    raw = read_sql_file(DDL / "procedures" / "GetUserById.sql")
    p = parse_procedure_text(raw)
    assert p.schema == "dbo"
    assert p.name == "GetUserById"
    assert any(prm.name == "@id" for prm in p.parameters)
    id_param = next(prm for prm in p.parameters if prm.name == "@id")
    assert "INT" in id_param.data_type.upper()
    assert id_param.direction == "in"
    assert "BEGIN" in p.body.upper()
    assert "dbo.Users" in p.dependencies_references


def test_function_preserves_body_with_params():
    raw = read_sql_file(DDL / "functions" / "FullName.sql")
    f = parse_function_text(raw)
    assert f.schema == "dbo"
    assert f.name == "FullName"
    assert len(f.parameters) == 2
    assert {p.name for p in f.parameters} == {"@first", "@last"}
    assert "RETURN" in f.body.upper()


def test_view_does_not_self_reference():
    raw = read_sql_file(DDL / "views" / "ActiveUsers.sql")
    v = parse_view_text(raw)
    assert "dbo.ActiveUsers" not in v.dependencies_references
