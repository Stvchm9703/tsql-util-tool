from tsql_util.diff.sql_emitter import emit_sql
from tsql_util.diff.table_diff import ColumnAdded, ColumnDropped, ColumnAltered
from tsql_util.diff.object_diff import ObjectReplaced
from tsql_util.schema import Column, Identifier, ViewDescription


def _ident() -> Identifier:
    return Identifier(schema="dbo", name="Users")


def test_emit_added_column_alter_table():
    changes = [
        ColumnAdded(
            table=_ident(),
            column=Column(name="Email", data_type="NVARCHAR(255)", nullable=False),
        )
    ]
    sql = emit_sql(changes)
    assert "ALTER TABLE [dbo].[Users] ADD [Email] NVARCHAR(255) NOT NULL" in sql


def test_emit_dropped_column():
    changes = [ColumnDropped(table=_ident(), column=Column(name="Old", data_type="INT"))]
    sql = emit_sql(changes)
    assert "DROP COLUMN [Old]" in sql


def test_emit_altered_column():
    changes = [
        ColumnAltered(
            table=_ident(),
            before=Column(name="Email", data_type="VARCHAR(50)", nullable=True),
            after=Column(name="Email", data_type="NVARCHAR(255)", nullable=False),
        )
    ]
    sql = emit_sql(changes)
    assert "ALTER COLUMN [Email] NVARCHAR(255) NOT NULL" in sql


def test_emit_drop_then_create_for_replaced_view():
    before = ViewDescription(
        schema="dbo", name="V1", body="CREATE VIEW dbo.V1 AS SELECT 1 AS x"
    )
    after = ViewDescription(
        schema="dbo", name="V1", body="CREATE VIEW dbo.V1 AS SELECT 2 AS x"
    )
    sql = emit_sql([ObjectReplaced(before=before, after=after)])
    lines = sql.splitlines()
    drop_idx = next(i for i, l in enumerate(lines) if "DROP VIEW" in l)
    create_idx = next(i for i, l in enumerate(lines) if "CREATE VIEW" in l)
    assert drop_idx < create_idx
