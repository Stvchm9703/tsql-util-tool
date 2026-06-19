"""Parse a sqlglot CREATE TABLE AST into a TableDescription dataclass."""

import re

from sqlglot import expressions as exp

from tsql_util.schema import (
    Column,
    Constraint,
    ConstraintType,
    ForeignKeyRef,
    Identity,
    TableDescription,
)

DEFAULT_SCHEMA = "dbo"

# T-SQL types that default to length 1 when no length is given.
_LENGTH_DEFAULT_ONE = {"CHAR", "NCHAR", "BINARY", "VARCHAR", "NVARCHAR", "VARBINARY"}

# A *column-level* `PRIMARY KEY CLUSTERED` / `UNIQUE NONCLUSTERED` qualifier that is
# NOT an index column list (i.e. not followed by "("). sqlglot's tsql dialect can't
# parse these, so we strip the standalone CLUSTERED/NONCLUSTERED word before parsing.
_INLINE_INDEX_QUALIFIER_RE = re.compile(
    r"\b(primary\s+key|unique)\s+(clustered|nonclustered)\b(?!\s*\()",
    re.IGNORECASE,
)
_LEADING_IDENT_RE = re.compile(r"\s*(\[[^\]]+\]|[A-Za-z_]\w*)")
_NON_COLUMN_HEADS = {"constraint", "primary", "unique", "foreign", "check", "index", "key"}


def prepare_table_sql(sql: str) -> tuple[str, dict[str, bool]]:
    """Make a CREATE TABLE parseable by sqlglot and capture inline CLUSTERED/NONCLUSTERED.

    sqlglot's tsql dialect rejects a column-level ``PRIMARY KEY CLUSTERED`` /
    ``UNIQUE NONCLUSTERED`` (it expects an index column list ``(...)``). We strip the
    standalone qualifier so the statement parses, and return a
    ``{column_name: is_clustered}`` map (True=CLUSTERED, False=NONCLUSTERED) so the
    flag is not lost. Table-level ``CONSTRAINT ... PRIMARY KEY CLUSTERED (col)`` is
    left untouched (the negative lookahead skips anything followed by ``(``).
    """
    clustered_by_column = _inline_clustered_map(sql)
    stripped = _INLINE_INDEX_QUALIFIER_RE.sub(r"\1", sql)
    return stripped, clustered_by_column


def _inline_clustered_map(sql: str) -> dict[str, bool]:
    body = _column_list_body(sql)
    if body is None:
        return {}
    result: dict[str, bool] = {}
    for segment in _split_top_level(body):
        m = _INLINE_INDEX_QUALIFIER_RE.search(segment)
        if m is None:
            continue
        head = _LEADING_IDENT_RE.match(segment)
        if head is None:
            continue
        col = head.group(1)
        if col.startswith("["):
            col = col[1:-1]
        # Skip table-level constraint segments (e.g. `constraint PK_x primary key ...`).
        if col.lower() in _NON_COLUMN_HEADS:
            continue
        result[col] = m.group(2).lower() == "clustered"
    return result


def _column_list_body(sql: str) -> str | None:
    """Return the text between the outermost ``( ... )`` of the column list."""
    start = sql.find("(")
    if start == -1:
        return None
    depth = 0
    for i in range(start, len(sql)):
        ch = sql[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return sql[start + 1 : i]
    return None


def _split_top_level(body: str) -> list[str]:
    """Split a column-list body on commas that sit at parenthesis depth 0."""
    segments: list[str] = []
    depth = 0
    current: list[str] = []
    for ch in body:
        if ch == "(":
            depth += 1
            current.append(ch)
        elif ch == ")":
            depth -= 1
            current.append(ch)
        elif ch == "," and depth == 0:
            segments.append("".join(current))
            current = []
        else:
            current.append(ch)
    if current:
        segments.append("".join(current))
    return segments


def _normalize_data_type(data_type: str) -> str:
    """Normalize length-less string/binary types to their T-SQL default length (1)."""
    base = data_type.strip()
    if "(" in base:
        return base
    if base.upper() in _LENGTH_DEFAULT_ONE:
        return f"{base}(1)"
    return base


def parse_table(
    node: exp.Create, *, clustered_by_column: dict[str, bool] | None = None
) -> TableDescription:
    """Parse a sqlglot ``exp.Create`` node (CREATE TABLE) into a ``TableDescription``.

    ``clustered_by_column`` carries the inline CLUSTERED/NONCLUSTERED flag per column
    (see ``prepare_table_sql``), which sqlglot drops because the qualifier is stripped
    before parsing.
    """
    if node.kind != "TABLE":
        raise ValueError(f"expected CREATE TABLE, got {node.kind}")
    clustered_by_column = clustered_by_column or {}

    schema_node = node.this  # exp.Schema wrapping a Table + column/constraint defs
    table_node = schema_node.this  # exp.Table
    db_ident = table_node.args.get("db")
    schema = db_ident.name if db_ident is not None else DEFAULT_SCHEMA
    name = table_node.name

    columns: list[Column] = []
    constraints: list[Constraint] = []
    deps: set[str] = set()

    for defn in schema_node.expressions:
        if isinstance(defn, exp.ColumnDef):
            col, inline_constraints = _column_from_def(defn, clustered_by_column)
            columns.append(col)
            constraints.extend(inline_constraints)
        elif isinstance(defn, exp.Constraint):
            c = _constraint_from_named_node(defn)
            if c is not None:
                constraints.append(c)
                if c.fk is not None:
                    deps.add(f"{c.fk.ref_schema}.{c.fk.ref_table}")

    # PK columns are implicitly NOT NULL in T-SQL.
    pk_cols = {
        col_name
        for con in constraints
        if con.type == ConstraintType.PRIMARY_KEY
        for col_name in con.columns
    }
    if pk_cols:
        columns = [
            Column(
                name=c.name,
                data_type=c.data_type,
                nullable=False if c.name in pk_cols else c.nullable,
                default=c.default,
                identity=c.identity,
                computed=c.computed,
                check=c.check,
                is_clustered=c.is_clustered,
            )
            for c in columns
        ]

    return TableDescription(
        schema=schema,
        name=name,
        columns=columns,
        constraints=constraints,
        dependencies_references=sorted(deps),
    )


def _column_from_def(
    defn: exp.ColumnDef, clustered_by_column: dict[str, bool] | None = None
) -> tuple[Column, list[Constraint]]:
    name = defn.name
    kind = defn.args.get("kind")
    raw_type = kind.sql(dialect="tsql") if kind is not None else ""
    data_type = _normalize_data_type(raw_type)
    nullable = True
    default: str | None = None
    identity: Identity | None = None
    computed: str | None = None
    check: str | None = None
    inline_pk_name: str | None = None
    inline_uq_name: str | None = None
    inline_pk_seen = False
    inline_uq_seen = False
    # CLUSTERED/NONCLUSTERED qualifier stripped before parsing (see prepare_table_sql).
    is_clustered = (clustered_by_column or {}).get(name)

    for c in defn.constraints or []:
        # Each constraint is wrapped in exp.ColumnConstraint; the actual kind is c.kind.
        ck = c.kind if isinstance(c, exp.ColumnConstraint) else c
        # An inline named constraint carries its name on the same wrapper's `this`.
        wrapper_name = None
        if isinstance(c, exp.ColumnConstraint):
            wn = c.args.get("this")
            if wn is not None and hasattr(wn, "name") and wn.name:
                wrapper_name = wn.name
        if isinstance(ck, exp.NotNullColumnConstraint):
            nullable = False
        elif isinstance(ck, exp.DefaultColumnConstraint):
            default = ck.this.sql(dialect="tsql") if ck.this is not None else None
        elif isinstance(ck, exp.GeneratedAsIdentityColumnConstraint):
            seed_node = ck.args.get("start")
            inc_node = ck.args.get("increment")
            seed = int(seed_node.this) if seed_node is not None else 1
            inc = int(inc_node.this) if inc_node is not None else 1
            identity = Identity(seed=seed, increment=inc)
        elif isinstance(ck, exp.AutoIncrementColumnConstraint):
            # Bare `IDENTITY` (no parentheses) — SQL Server defaults: seed=1, increment=1.
            identity = Identity(seed=1, increment=1)
        elif isinstance(ck, exp.ComputedColumnConstraint):
            computed = ck.this.sql(dialect="tsql") if ck.this is not None else None
        elif isinstance(ck, exp.CheckColumnConstraint):
            check = ck.this.sql(dialect="tsql") if ck.this is not None else None
        elif isinstance(ck, exp.PrimaryKeyColumnConstraint):
            inline_pk_seen = True
            if wrapper_name:
                inline_pk_name = wrapper_name
        elif isinstance(ck, exp.UniqueColumnConstraint):
            inline_uq_seen = True
            if wrapper_name:
                inline_uq_name = wrapper_name

    # SQL Server identity columns are implicitly NOT NULL.
    if identity is not None:
        nullable = False

    col = Column(
        name=name,
        data_type=data_type,
        nullable=nullable,
        default=default,
        identity=identity,
        computed=computed,
        check=check,
        is_clustered=is_clustered if (inline_pk_seen or inline_uq_seen) else None,
    )
    inline_constraints: list[Constraint] = []
    if inline_pk_seen:
        inline_constraints.append(
            Constraint(
                type=ConstraintType.PRIMARY_KEY,
                name=inline_pk_name or f"PK_{name}",
                columns=[name],
                clustered=is_clustered,
            )
        )
    if inline_uq_seen:
        inline_constraints.append(
            Constraint(
                type=ConstraintType.UNIQUE,
                name=inline_uq_name or f"UQ_{name}",
                columns=[name],
                clustered=is_clustered,
            )
        )
    return col, inline_constraints


def _constraint_from_named_node(node: exp.Constraint) -> Constraint | None:
    """Extract a ``Constraint`` from a named table-level ``exp.Constraint`` node.

    In this version of sqlglot, a named constraint like
    ``CONSTRAINT PK_Foo PRIMARY KEY CLUSTERED (Id)`` is parsed as::

        exp.Constraint(
            this=Identifier("PK_Foo"),
            expressions=[PrimaryKeyColumnConstraint(), ClusteredColumnConstraint(...)]
        )

    and a FOREIGN KEY becomes::

        exp.Constraint(
            this=Identifier("FK_..."),
            expressions=[ForeignKey(expressions=[Identifier...], reference=Reference(...))]
        )
    """
    ident = node.args.get("this")
    name = ident.name if ident is not None and hasattr(ident, "name") else ""
    exprs = list(node.expressions or [])

    # Check for PRIMARY KEY (PrimaryKeyColumnConstraint present in expressions list)
    if any(isinstance(e, exp.PrimaryKeyColumnConstraint) for e in exprs):
        clustered = any(isinstance(e, exp.ClusteredColumnConstraint) for e in exprs)
        # Extract column names from ClusteredColumnConstraint's Ordered nodes
        cols: list[str] = []
        for e in exprs:
            if isinstance(e, exp.ClusteredColumnConstraint):
                # ClusteredColumnConstraint stores column list in `this`, not `expressions`
                ordered_items = e.this if isinstance(e.this, list) else (e.expressions or [])
                for ordered in ordered_items:
                    # ordered is exp.Ordered; ordered.this is exp.Column
                    col_node = ordered.this if isinstance(ordered, exp.Ordered) else ordered
                    if isinstance(col_node, exp.Column) or hasattr(col_node, "name"):
                        cols.append(col_node.name)
        return Constraint(
            type=ConstraintType.PRIMARY_KEY,
            name=name,
            columns=cols,
            clustered=clustered if clustered else None,
        )

    # Check for UNIQUE
    for e in exprs:
        if isinstance(e, exp.UniqueColumnConstraint):
            cols = _unique_cols(e)
            return Constraint(
                type=ConstraintType.UNIQUE,
                name=name,
                columns=cols,
            )

    # Check for FOREIGN KEY
    for e in exprs:
        if isinstance(e, exp.ForeignKey):
            return _fk_constraint(name, e)

    # Check for CHECK constraint
    for e in exprs:
        if isinstance(e, exp.CheckColumnConstraint):
            expr = e.this.sql(dialect="tsql") if e.this is not None else ""
            return Constraint(
                type=ConstraintType.CHECK,
                name=name,
                columns=[],
                expression=expr,
            )

    return None


def _unique_cols(node: exp.UniqueColumnConstraint) -> list[str]:
    """Extract column names from a UniqueColumnConstraint node.

    The ``this`` attribute is a ``Schema`` whose ``expressions`` hold ``Identifier`` nodes.
    """
    inner = node.this
    if isinstance(inner, exp.Schema):
        return [ident.name for ident in inner.expressions if hasattr(ident, "name")]
    if inner is not None and hasattr(inner, "name"):
        return [inner.name]
    return []


def _fk_constraint(name: str, node: exp.ForeignKey) -> Constraint:
    """Build a FOREIGN KEY ``Constraint`` from an ``exp.ForeignKey`` node.

    The node shape is::

        ForeignKey(
            expressions=[Identifier("UserId"), ...],
            reference=Reference(
                this=Schema(
                    this=Table(this=Identifier("Users"), db=Identifier("dbo")),
                    expressions=[Identifier("Id"), ...]
                ),
                options=["ON DELETE NO ACTION", "ON UPDATE NO ACTION"]
            )
        )
    """
    fk_cols = [ident.name for ident in node.expressions if hasattr(ident, "name")]

    ref_schema_name = DEFAULT_SCHEMA
    ref_table_name = ""
    ref_columns: list[str] = []
    on_delete = "NO ACTION"
    on_update = "NO ACTION"

    ref = node.args.get("reference")
    if ref is not None:
        ref_schema_obj = ref.this  # exp.Schema
        if isinstance(ref_schema_obj, exp.Schema):
            ref_table_node = ref_schema_obj.this  # exp.Table
            if isinstance(ref_table_node, exp.Table):
                db_ident = ref_table_node.args.get("db")
                ref_schema_name = db_ident.name if db_ident is not None else DEFAULT_SCHEMA
                ref_table_name = ref_table_node.name
            ref_columns = [
                ident.name for ident in ref_schema_obj.expressions if hasattr(ident, "name")
            ]

        # options is a list of strings like "ON DELETE NO ACTION"
        options = ref.args.get("options") or []
        for opt in options:
            opt_upper = str(opt).upper()
            if opt_upper.startswith("ON DELETE"):
                on_delete = opt_upper.removeprefix("ON DELETE").strip()
            elif opt_upper.startswith("ON UPDATE"):
                on_update = opt_upper.removeprefix("ON UPDATE").strip()

    return Constraint(
        type=ConstraintType.FOREIGN_KEY,
        name=name,
        columns=fk_cols,
        fk=ForeignKeyRef(
            ref_schema=ref_schema_name,
            ref_table=ref_table_name,
            ref_columns=ref_columns,
            on_delete=on_delete,
            on_update=on_update,
        ),
    )
