from tsql_util.diff.table_diff import (
    ColumnAdded,
    ColumnAltered,
    ColumnDropped,
    ConstraintAdded,
    ConstraintDropped,
    diff_tables,
)
from tsql_util.schema import Column, Constraint, ConstraintType, ForeignKeyRef, TableDescription


def _table(*cols: Column, constraints: list[Constraint] | None = None) -> TableDescription:
    return TableDescription(
        schema="dbo", name="Users", columns=list(cols), constraints=constraints or []
    )


# ---------------------------------------------------------------------------
# Existing column tests
# ---------------------------------------------------------------------------


def test_added_column_detected():
    a = _table(Column(name="Id", data_type="INT", nullable=False))
    b = _table(
        Column(name="Id", data_type="INT", nullable=False),
        Column(name="Email", data_type="NVARCHAR(255)", nullable=False),
    )
    changes = diff_tables(a, b)
    assert any(isinstance(c, ColumnAdded) and c.column.name == "Email" for c in changes)


def test_data_type_change_detected():
    a = _table(Column(name="Email", data_type="VARCHAR(50)", nullable=False))
    b = _table(Column(name="Email", data_type="NVARCHAR(255)", nullable=False))
    changes = diff_tables(a, b)
    assert any(
        isinstance(c, ColumnAltered) and c.before.data_type != c.after.data_type
        for c in changes
    )


def test_dropped_column_detected():
    a = _table(
        Column(name="Id", data_type="INT", nullable=False),
        Column(name="OldCol", data_type="INT", nullable=True),
    )
    b = _table(Column(name="Id", data_type="INT", nullable=False))
    changes = diff_tables(a, b)
    assert any(isinstance(c, ColumnDropped) and c.column.name == "OldCol" for c in changes)


def test_no_changes_for_identical_tables():
    a = _table(Column(name="Id", data_type="INT", nullable=False))
    changes = diff_tables(a, a)
    assert changes == []


# ---------------------------------------------------------------------------
# Structural constraint identity — hash-suffix names must NOT produce changes
# ---------------------------------------------------------------------------


def test_pk_with_different_hash_name_produces_no_change():
    """PK constraints that differ only in their auto-generated hash suffix are identical."""
    col = Column(name="Id", data_type="INT", nullable=False)
    pk_dev = Constraint(
        type=ConstraintType.PRIMARY_KEY,
        name="PK__CashCoun__3214EC07CF287F50",
        columns=["Id"],
        clustered=True,
    )
    pk_sit = Constraint(
        type=ConstraintType.PRIMARY_KEY,
        name="PK__CashCoun__3214EC07AB999999",
        columns=["Id"],
        clustered=True,
    )
    a = _table(col, constraints=[pk_dev])
    b = _table(col, constraints=[pk_sit])
    changes = diff_tables(a, b)
    assert changes == [], f"Expected no changes, got: {changes}"


def test_fk_with_different_hash_name_produces_no_change():
    """FK constraints that differ only in their auto-generated hash suffix are identical."""
    col_id = Column(name="Id", data_type="INT", nullable=False)
    col_dev = Column(name="DeviceId", data_type="INT", nullable=True)
    fk_ref = ForeignKeyRef(
        ref_schema="dbo",
        ref_table="PosTerminalDevice",
        ref_columns=["Id"],
        on_delete="NO ACTION",
        on_update="NO ACTION",
    )
    fk_dev = Constraint(
        type=ConstraintType.FOREIGN_KEY,
        name="FK__CashCount__Devic__272FB2E8",
        columns=["DeviceId"],
        fk=fk_ref,
    )
    fk_sit = Constraint(
        type=ConstraintType.FOREIGN_KEY,
        name="FK__CashCount__Devic__99AABBCC",
        columns=["DeviceId"],
        fk=fk_ref,
    )
    a = _table(col_id, col_dev, constraints=[fk_dev])
    b = _table(col_id, col_dev, constraints=[fk_sit])
    changes = diff_tables(a, b)
    assert changes == [], f"Expected no changes, got: {changes}"


def test_unique_with_different_name_produces_no_change():
    """UNIQUE constraints with the same columns but different names are structurally identical."""
    col = Column(name="Email", data_type="NVARCHAR(255)", nullable=False)
    uq_a = Constraint(type=ConstraintType.UNIQUE, name="UQ__T__Email__DEV", columns=["Email"])
    uq_b = Constraint(type=ConstraintType.UNIQUE, name="UQ__T__Email__SIT", columns=["Email"])
    a = _table(col, constraints=[uq_a])
    b = _table(col, constraints=[uq_b])
    changes = diff_tables(a, b)
    assert changes == [], f"Expected no changes, got: {changes}"


def test_check_with_same_expression_but_different_name_produces_no_change():
    """CHECK constraints with normalised-equal expressions are structurally identical."""
    col = Column(name="Age", data_type="INT", nullable=False)
    ck_a = Constraint(
        type=ConstraintType.CHECK, name="CK_Age_DEV", columns=[], expression="Age > 0"
    )
    # Equivalent expression with extra whitespace / different casing
    ck_b = Constraint(
        type=ConstraintType.CHECK, name="CK_Age_SIT", columns=[], expression="age  >  0"
    )
    a = _table(col, constraints=[ck_a])
    b = _table(col, constraints=[ck_b])
    changes = diff_tables(a, b)
    assert changes == [], f"Expected no changes, got: {changes}"


def test_genuine_pk_structure_change_is_detected():
    """A real PK column-set change must still be emitted."""
    col_id = Column(name="Id", data_type="INT", nullable=False)
    col_code = Column(name="Code", data_type="INT", nullable=False)
    pk_a = Constraint(
        type=ConstraintType.PRIMARY_KEY, name="PK__T__DEV", columns=["Id"], clustered=True
    )
    pk_b = Constraint(
        type=ConstraintType.PRIMARY_KEY, name="PK__T__SIT", columns=["Code"], clustered=True
    )
    a = _table(col_id, col_code, constraints=[pk_a])
    b = _table(col_id, col_code, constraints=[pk_b])
    changes = diff_tables(a, b)
    assert any(isinstance(c, ConstraintDropped) for c in changes)
    assert any(isinstance(c, ConstraintAdded) for c in changes)


def test_genuine_fk_ref_table_change_is_detected():
    """An FK pointing to a different ref table is a real change."""
    col = Column(name="DeviceId", data_type="INT", nullable=True)
    fk_a = Constraint(
        type=ConstraintType.FOREIGN_KEY,
        name="FK__T__OLD",
        columns=["DeviceId"],
        fk=ForeignKeyRef(
            ref_schema="dbo", ref_table="OldTable", ref_columns=["Id"],
            on_delete="NO ACTION", on_update="NO ACTION",
        ),
    )
    fk_b = Constraint(
        type=ConstraintType.FOREIGN_KEY,
        name="FK__T__NEW",
        columns=["DeviceId"],
        fk=ForeignKeyRef(
            ref_schema="dbo", ref_table="NewTable", ref_columns=["Id"],
            on_delete="NO ACTION", on_update="NO ACTION",
        ),
    )
    a = _table(col, constraints=[fk_a])
    b = _table(col, constraints=[fk_b])
    changes = diff_tables(a, b)
    assert any(isinstance(c, ConstraintDropped) for c in changes)
    assert any(isinstance(c, ConstraintAdded) for c in changes)


# ---------------------------------------------------------------------------
# One-sided auto-hash-named constraint suppression
# ---------------------------------------------------------------------------


def test_one_sided_auto_named_pk_drop_suppressed():
    """A PK that only exists on the 'before' side is suppressed when its name
    matches the SQL Server auto-generated hash pattern."""
    col = Column(name="Id", data_type="INT", nullable=False)
    pk_auto = Constraint(
        type=ConstraintType.PRIMARY_KEY,
        name="PK__CashCoun__53AD53A4",
        columns=["Id"],
        clustered=True,
    )
    a = _table(col, constraints=[pk_auto])
    b = _table(col, constraints=[])
    changes = diff_tables(a, b)
    assert changes == [], f"Expected no changes, got: {changes}"


def test_one_sided_auto_named_fk_add_suppressed():
    """An FK that only exists on the 'after' side is suppressed when its name
    matches the SQL Server auto-generated hash pattern."""
    col_id = Column(name="Id", data_type="INT", nullable=False)
    col_dev = Column(name="DeviceId", data_type="INT", nullable=True)
    fk_auto = Constraint(
        type=ConstraintType.FOREIGN_KEY,
        name="FK__CashCount__Devic__53AD53A4",
        columns=["DeviceId"],
        fk=ForeignKeyRef(
            ref_schema="dbo", ref_table="PosTerminalDevice", ref_columns=["Id"],
            on_delete="NO ACTION", on_update="NO ACTION",
        ),
    )
    a = _table(col_id, col_dev, constraints=[])
    b = _table(col_id, col_dev, constraints=[fk_auto])
    changes = diff_tables(a, b)
    assert changes == [], f"Expected no changes, got: {changes}"


def test_one_sided_explicitly_named_constraint_still_reported():
    """A one-sided constraint with an explicit (non-hash) name must still be
    reported as a genuine drop, not suppressed."""
    col = Column(name="Age", data_type="INT", nullable=False)
    ck_explicit = Constraint(
        type=ConstraintType.CHECK, name="CK_Age_Explicit", columns=[], expression="Age > 0"
    )
    a = _table(col, constraints=[ck_explicit])
    b = _table(col, constraints=[])
    changes = diff_tables(a, b)
    assert any(
        isinstance(c, ConstraintDropped) and c.constraint.name == "CK_Age_Explicit"
        for c in changes
    )


# ---------------------------------------------------------------------------
# Nullability-only column change
# ---------------------------------------------------------------------------


def test_nullability_change_detected():
    """A column that only changes nullable=True -> nullable=False is detected."""
    a = _table(Column(name="Email", data_type="NVARCHAR(255)", nullable=True))
    b = _table(Column(name="Email", data_type="NVARCHAR(255)", nullable=False))
    changes = diff_tables(a, b)
    assert any(
        isinstance(c, ColumnAltered)
        and c.before.nullable is True
        and c.after.nullable is False
        for c in changes
    )


# ---------------------------------------------------------------------------
# Default-only column change
# ---------------------------------------------------------------------------


def test_default_add_detected():
    """Adding a DEFAULT to an existing column is detected as ColumnAltered."""
    a = _table(Column(name="CreatedAt", data_type="DATETIME2", nullable=False, default=None))
    b = _table(
        Column(name="CreatedAt", data_type="DATETIME2", nullable=False, default="SYSUTCDATETIME()")
    )
    changes = diff_tables(a, b)
    assert any(
        isinstance(c, ColumnAltered)
        and c.before.default is None
        and c.after.default == "SYSUTCDATETIME()"
        for c in changes
    )
