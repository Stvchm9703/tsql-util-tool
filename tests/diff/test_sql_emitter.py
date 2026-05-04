from tsql_util.diff.index_diff import IndexAdded, IndexDropped, IndexReplaced
from tsql_util.diff.object_diff import ObjectAdded, ObjectDropped, ObjectReplaced
from tsql_util.diff.sql_emitter import emit_sql
from tsql_util.diff.table_diff import (
    ColumnAdded,
    ColumnAltered,
    ColumnDropped,
    ConstraintAdded,
    ConstraintDropped,
)
from tsql_util.schema import (
    Column,
    Constraint,
    ConstraintType,
    ForeignKeyRef,
    Identity,
    Identifier,
    IndexColumn,
    IndexDescription,
    ProcedureDescription,
    ViewDescription,
)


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


def test_emit_added_object():
    view = ViewDescription(schema="dbo", name="V1", body="CREATE VIEW dbo.V1 AS SELECT 1 AS x")
    sql = emit_sql([ObjectAdded(obj=view)])
    assert "CREATE VIEW" in sql


def test_emit_dropped_object():
    proc = ProcedureDescription(schema="dbo", name="P1", body="CREATE PROCEDURE dbo.P1 AS SELECT 1")
    sql = emit_sql([ObjectDropped(obj=proc)])
    assert "DROP PROCEDURE" in sql


def test_emit_index_added():
    idx = IndexDescription(
        schema="dbo", table="T", name="IX_1", unique=False, clustered=False,
        columns=[IndexColumn(name="Col", direction="ASC")],
    )
    sql = emit_sql([IndexAdded(index=idx)])
    assert "CREATE" in sql and "INDEX" in sql


def test_emit_index_dropped():
    idx = IndexDescription(
        schema="dbo", table="T", name="IX_1", unique=False, clustered=False,
        columns=[IndexColumn(name="Col", direction="ASC")],
    )
    sql = emit_sql([IndexDropped(index=idx)])
    assert "DROP INDEX" in sql


def test_emit_index_replaced():
    a = IndexDescription(
        schema="dbo", table="T", name="IX_1", unique=False, clustered=False,
        columns=[IndexColumn(name="A", direction="ASC")],
    )
    b = IndexDescription(
        schema="dbo", table="T", name="IX_1", unique=True, clustered=False,
        columns=[IndexColumn(name="B", direction="DESC")],
    )
    sql = emit_sql([IndexReplaced(before=a, after=b)])
    assert "DROP INDEX" in sql
    assert "CREATE" in sql


def test_emit_constraint_added_pk():
    con = Constraint(type=ConstraintType.PRIMARY_KEY, name="PK_T", columns=["Id"], clustered=True)
    sql = emit_sql([ConstraintAdded(table=_ident(), constraint=con)])
    assert "PRIMARY KEY" in sql and "CLUSTERED" in sql


def test_emit_constraint_added_unique():
    con = Constraint(type=ConstraintType.UNIQUE, name="UQ_T", columns=["Email"])
    sql = emit_sql([ConstraintAdded(table=_ident(), constraint=con)])
    assert "UNIQUE" in sql


def test_emit_constraint_added_fk():
    con = Constraint(
        type=ConstraintType.FOREIGN_KEY,
        name="FK_T",
        columns=["UserId"],
        fk=ForeignKeyRef(
            ref_schema="dbo", ref_table="Users", ref_columns=["Id"],
            on_delete="CASCADE", on_update="NO ACTION",
        ),
    )
    sql = emit_sql([ConstraintAdded(table=_ident(), constraint=con)])
    assert "FOREIGN KEY" in sql and "CASCADE" in sql


def test_emit_constraint_added_check():
    con = Constraint(
        type=ConstraintType.CHECK, name="CK_T", columns=[], expression="Age > 0"
    )
    sql = emit_sql([ConstraintAdded(table=_ident(), constraint=con)])
    assert "CHECK" in sql


def test_emit_constraint_dropped():
    con = Constraint(type=ConstraintType.UNIQUE, name="UQ_T", columns=["Email"])
    sql = emit_sql([ConstraintDropped(table=_ident(), constraint=con)])
    assert "DROP CONSTRAINT" in sql


def test_emit_column_with_identity():
    col = Column(name="Id", data_type="INT", nullable=False, identity=Identity(seed=1, increment=1))
    sql = emit_sql([ColumnAdded(table=_ident(), column=col)])
    assert "IDENTITY(1,1)" in sql


def test_emit_column_with_default():
    col = Column(name="CreatedAt", data_type="DATETIME2", nullable=False, default="SYSUTCDATETIME()")
    sql = emit_sql([ColumnAdded(table=_ident(), column=col)])
    assert "DEFAULT" in sql
