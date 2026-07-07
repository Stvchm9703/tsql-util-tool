"""Extract schema objects from a live MS SQL database via sys.* catalog views."""

from __future__ import annotations

from typing import TYPE_CHECKING

from tsql_util.parse.body_format import clean_routine_body
from tsql_util.schema import (
    AliasTypeDescription,
    Column,
    Constraint,
    ConstraintType,
    ForeignKeyRef,
    FunctionDescription,
    Identity,
    IndexColumn,
    IndexDescription,
    Parameter,
    ProcedureDescription,
    SynonymDescription,
    TableDescription,
    TableTypeDescription,
    ViewDescription,
)

if TYPE_CHECKING:
    import pyodbc


def extract_tables(conn: pyodbc.Connection) -> list[TableDescription]:
    cur = conn.cursor()
    tables: list[TableDescription] = []

    cur.execute(
        """
        SELECT s.name AS schema_name, t.name AS table_name, t.object_id
        FROM sys.tables t
        JOIN sys.schemas s ON t.schema_id = s.schema_id
        ORDER BY s.name, t.name
        """
    )
    for schema, name, obj_id in cur.fetchall():
        columns = _extract_columns(conn, obj_id)
        constraints = _extract_constraints(conn, obj_id, schema)
        deps = [
            f"{c.fk.ref_schema}.{c.fk.ref_table}" for c in constraints if c.fk
        ]
        tables.append(
            TableDescription(
                schema=schema,
                name=name,
                columns=columns,
                constraints=constraints,
                dependencies_references=sorted(set(deps)),
            )
        )
    return tables


def _extract_columns(conn: pyodbc.Connection, obj_id: int) -> list[Column]:
    cur = conn.cursor()
    cur.execute(
        """
        SELECT
            c.name,
            tp.name AS type_name,
            c.max_length, c.precision, c.scale,
            c.is_nullable,
            c.is_identity,
            CAST(ic.seed_value AS BIGINT),
            CAST(ic.increment_value AS BIGINT),
            dc.definition AS default_expr,
            cc.definition AS computed_expr
        FROM sys.columns c
        JOIN sys.types tp ON c.user_type_id = tp.user_type_id
        LEFT JOIN sys.identity_columns ic ON ic.object_id = c.object_id AND ic.column_id = c.column_id
        LEFT JOIN sys.default_constraints dc ON dc.parent_object_id = c.object_id AND dc.parent_column_id = c.column_id
        LEFT JOIN sys.computed_columns cc ON cc.object_id = c.object_id AND cc.column_id = c.column_id
        WHERE c.object_id = ?
        ORDER BY c.column_id
        """,
        obj_id,
    )
    cols: list[Column] = []
    for row in cur.fetchall():
        (
            name,
            type_name,
            max_len,
            prec,
            scale,
            is_null,
            is_id,
            seed,
            inc,
            default_expr,
            computed,
        ) = row
        data_type = _format_type(type_name, max_len, prec, scale)
        identity = (
            Identity(seed=int(seed), increment=int(inc)) if is_id else None
        )
        cols.append(
            Column(
                name=name,
                data_type=data_type,
                nullable=bool(is_null),
                default=default_expr,
                identity=identity,
                computed=computed,
            )
        )
    return cols


def _format_type(type_name: str, max_len: int, prec: int, scale: int) -> str:
    t = type_name.upper()
    if t in ("NVARCHAR", "NCHAR"):
        length = "MAX" if max_len == -1 else str(max_len // 2)
        return f"{t}({length})"
    if t in ("VARCHAR", "CHAR", "VARBINARY", "BINARY"):
        length = "MAX" if max_len == -1 else str(max_len)
        return f"{t}({length})"
    if t in ("DECIMAL", "NUMERIC"):
        return f"{t}({prec},{scale})"
    if t in ("FLOAT", "REAL"):
        return type_name
    return type_name


def _extract_constraints(
    conn: pyodbc.Connection, obj_id: int, schema: str
) -> list[Constraint]:
    cur = conn.cursor()
    constraints: list[Constraint] = []

    # Primary keys and unique constraints
    cur.execute(
        """
        SELECT
            kc.name,
            kc.type,
            idx.is_unique,
            idx.type_desc,
            STRING_AGG(c.name, ',') WITHIN GROUP (ORDER BY ic.key_ordinal) AS cols
        FROM sys.key_constraints kc
        JOIN sys.indexes idx ON idx.object_id = kc.parent_object_id AND idx.index_id = kc.unique_index_id
        JOIN sys.index_columns ic ON ic.object_id = idx.object_id AND ic.index_id = idx.index_id
        JOIN sys.columns c ON c.object_id = ic.object_id AND c.column_id = ic.column_id
        WHERE kc.parent_object_id = ?
        GROUP BY kc.name, kc.type, idx.is_unique, idx.type_desc
        """,
        obj_id,
    )
    for name, ktype, is_unique, type_desc, cols_str in cur.fetchall():
        cols = [c.strip() for c in cols_str.split(",")]
        clustered = type_desc == "CLUSTERED"
        if ktype == "PK":
            constraints.append(
                Constraint(
                    type=ConstraintType.PRIMARY_KEY,
                    name=name,
                    columns=cols,
                    clustered=clustered,
                )
            )
        elif ktype == "UQ":
            constraints.append(
                Constraint(type=ConstraintType.UNIQUE, name=name, columns=cols)
            )

    # Foreign keys
    cur.execute(
        """
        SELECT
            fk.name,
            STRING_AGG(pc.name, ',') WITHIN GROUP (ORDER BY fkc.constraint_column_id) AS fk_cols,
            rs.name AS ref_schema,
            rt.name AS ref_table,
            STRING_AGG(rc.name, ',') WITHIN GROUP (ORDER BY fkc.constraint_column_id) AS ref_cols,
            fk.delete_referential_action_desc,
            fk.update_referential_action_desc
        FROM sys.foreign_keys fk
        JOIN sys.foreign_key_columns fkc ON fkc.constraint_object_id = fk.object_id
        JOIN sys.columns pc ON pc.object_id = fkc.parent_object_id AND pc.column_id = fkc.parent_column_id
        JOIN sys.tables rt ON rt.object_id = fkc.referenced_object_id
        JOIN sys.schemas rs ON rs.schema_id = rt.schema_id
        JOIN sys.columns rc ON rc.object_id = fkc.referenced_object_id AND rc.column_id = fkc.referenced_column_id
        WHERE fk.parent_object_id = ?
        GROUP BY fk.name, rs.name, rt.name, fk.delete_referential_action_desc, fk.update_referential_action_desc
        """,
        obj_id,
    )
    for (
        name,
        fk_cols,
        ref_schema,
        ref_table,
        ref_cols,
        on_delete,
        on_update,
    ) in cur.fetchall():
        constraints.append(
            Constraint(
                type=ConstraintType.FOREIGN_KEY,
                name=name,
                columns=[c.strip() for c in fk_cols.split(",")],
                fk=ForeignKeyRef(
                    ref_schema=ref_schema,
                    ref_table=ref_table,
                    ref_columns=[c.strip() for c in ref_cols.split(",")],
                    on_delete=on_delete.replace("_", " "),
                    on_update=on_update.replace("_", " "),
                ),
            )
        )

    return constraints


def _body(conn: pyodbc.Connection, obj_id: int) -> str:
    cur = conn.cursor()
    cur.execute(
        "SELECT definition FROM sys.sql_modules WHERE object_id = ?", obj_id
    )
    row = cur.fetchone()
    return row[0] if row else ""


def _module_deps(conn: pyodbc.Connection, obj_id: int) -> list[str]:
    """Return sorted unique 'schema.name' refs for a module (view/proc/func)."""
    cur = conn.cursor()
    refs: set[str] = set()
    try:
        cur.execute(
            """
            SELECT DISTINCT
                ISNULL(referenced_schema_name, 'dbo') AS s,
                referenced_entity_name AS n
            FROM sys.sql_expression_dependencies
            WHERE referencing_id = ? AND referenced_entity_name IS NOT NULL
            """,
            obj_id,
        )
        for s, n in cur.fetchall():
            refs.add(f"{s}.{n}")
    except Exception:
        pass
    return sorted(refs)


def _param_type_deps(conn: pyodbc.Connection, obj_id: int) -> list[str]:
    """Return user-defined types referenced by parameters of an object."""
    cur = conn.cursor()
    refs: set[str] = set()
    try:
        cur.execute(
            """
            SELECT DISTINCT s.name, tp.name
            FROM sys.parameters p
            JOIN sys.types tp ON tp.user_type_id = p.user_type_id
            JOIN sys.schemas s ON s.schema_id = tp.schema_id
            WHERE p.object_id = ? AND tp.is_user_defined = 1
            """,
            obj_id,
        )
        for s, n in cur.fetchall():
            refs.add(f"{s}.{n}")
    except Exception:
        pass
    return sorted(refs)


def extract_views(conn: pyodbc.Connection) -> list[ViewDescription]:
    cur = conn.cursor()
    cur.execute(
        """
        SELECT s.name, o.name, o.object_id
        FROM sys.objects o
        JOIN sys.schemas s ON o.schema_id = s.schema_id
        WHERE o.type = 'V'
        ORDER BY s.name, o.name
        """
    )
    views = []
    for schema, name, obj_id in cur.fetchall():
        body = clean_routine_body(_body(conn, obj_id), pretty=False)
        deps = _module_deps(conn, obj_id)
        views.append(
            ViewDescription(
                schema=schema,
                name=name,
                body=body,
                dependencies_references=deps,
            )
        )
    return views


def extract_procedures(conn: pyodbc.Connection) -> list[ProcedureDescription]:
    cur = conn.cursor()
    cur.execute(
        """
        SELECT s.name, o.name, o.object_id
        FROM sys.objects o
        JOIN sys.schemas s ON o.schema_id = s.schema_id
        WHERE o.type = 'P'
        ORDER BY s.name, o.name
        """
    )
    procs = []
    for schema, name, obj_id in cur.fetchall():
        body = clean_routine_body(_body(conn, obj_id), pretty=False)
        params = _extract_params(conn, obj_id)
        deps = sorted(
            set(_module_deps(conn, obj_id))
            | set(_param_type_deps(conn, obj_id))
        )
        procs.append(
            ProcedureDescription(
                schema=schema,
                name=name,
                body=body,
                parameters=params,
                dependencies_references=deps,
            )
        )
    return procs


def extract_functions(conn: pyodbc.Connection) -> list[FunctionDescription]:
    cur = conn.cursor()
    cur.execute(
        """
        SELECT s.name, o.name, o.object_id
        FROM sys.objects o
        JOIN sys.schemas s ON o.schema_id = s.schema_id
        WHERE o.type IN ('FN', 'IF', 'TF')
        ORDER BY s.name, o.name
        """
    )
    funcs = []
    for schema, name, obj_id in cur.fetchall():
        body = clean_routine_body(_body(conn, obj_id), pretty=False)
        params = _extract_params(conn, obj_id)
        deps = sorted(
            set(_module_deps(conn, obj_id))
            | set(_param_type_deps(conn, obj_id))
        )
        funcs.append(
            FunctionDescription(
                schema=schema,
                name=name,
                body=body,
                parameters=params,
                dependencies_references=deps,
            )
        )
    return funcs


def _extract_params(conn: pyodbc.Connection, obj_id: int) -> list[Parameter]:
    cur = conn.cursor()
    cur.execute(
        """
        SELECT p.name, tp.name, p.max_length, p.precision, p.scale, p.is_output
        FROM sys.parameters p
        JOIN sys.types tp ON p.user_type_id = tp.user_type_id
        WHERE p.object_id = ? AND p.parameter_id > 0
        ORDER BY p.parameter_id
        """,
        obj_id,
    )
    return [
        Parameter(
            name=name,
            data_type=_format_type(tp, max_len, prec, scale),
            direction="out" if is_output else "in",
        )
        for name, tp, max_len, prec, scale, is_output in cur.fetchall()
    ]


def extract_indexes(conn: pyodbc.Connection) -> list[IndexDescription]:
    cur = conn.cursor()
    cur.execute(
        """
        SELECT
            s.name AS schema_name,
            t.name AS table_name,
            i.name AS index_name,
            i.is_unique,
            i.type_desc,
            STRING_AGG(c.name + ':' + CASE ic.is_descending_key WHEN 1 THEN 'DESC' ELSE 'ASC' END, ',')
                WITHIN GROUP (ORDER BY ic.key_ordinal) AS cols,
            STUFF((
                SELECT ',' + ic2.name
                FROM sys.index_columns iic
                JOIN sys.columns ic2 ON ic2.object_id = iic.object_id AND ic2.column_id = iic.column_id
                WHERE iic.object_id = i.object_id AND iic.index_id = i.index_id AND iic.is_included_column = 1
                FOR XML PATH('')
            ), 1, 1, '') AS inc_cols,
            i.filter_definition
        FROM sys.indexes i
        JOIN sys.tables t ON t.object_id = i.object_id
        JOIN sys.schemas s ON s.schema_id = t.schema_id
        JOIN sys.index_columns ic ON ic.object_id = i.object_id AND ic.index_id = i.index_id
        JOIN sys.columns c ON c.object_id = ic.object_id AND c.column_id = ic.column_id
        WHERE i.is_primary_key = 0 AND i.is_unique_constraint = 0
          AND ic.is_included_column = 0
        GROUP BY s.name, t.name, i.name, i.is_unique, i.type_desc, i.object_id, i.index_id, i.filter_definition
        ORDER BY s.name, t.name, i.name
        """
    )
    indexes = []
    for (
        schema,
        table,
        name,
        is_unique,
        type_desc,
        cols_str,
        inc_str,
        filter_def,
    ) in cur.fetchall():
        cols = [
            IndexColumn(name=p.split(":")[0], direction=p.split(":")[1])
            for p in cols_str.split(",")
            if p
        ]
        inc = [c.strip() for c in (inc_str or "").split(",") if c.strip()]
        indexes.append(
            IndexDescription(
                schema=schema,
                table=table,
                name=name,
                unique=bool(is_unique),
                clustered=type_desc == "CLUSTERED",
                columns=cols,
                include=inc,
                filter=filter_def,
            )
        )
    return indexes


def extract_synonyms(conn: pyodbc.Connection) -> list[SynonymDescription]:
    cur = conn.cursor()
    cur.execute(
        """
        SELECT s.name, sn.name, sn.base_object_name
        FROM sys.synonyms sn
        JOIN sys.schemas s ON sn.schema_id = s.schema_id
        ORDER BY s.name, sn.name
        """
    )
    syns = []
    for schema, name, base in cur.fetchall():
        # base is like [dbo].[TableName] or server.db.schema.table
        parts = [p.strip("[]") for p in base.split(".")]
        target_schema = parts[-2] if len(parts) >= 2 else "dbo"
        target_name = parts[-1] if parts else base
        syns.append(
            SynonymDescription(
                schema=schema,
                name=name,
                target_schema=target_schema,
                target_name=target_name,
            )
        )
    return syns


def extract_alias_types(
    conn: pyodbc.Connection,
) -> list[AliasTypeDescription]:
    cur = conn.cursor()
    cur.execute(
        """
        SELECT s.name, t.name, bt.name, t.is_nullable
        FROM sys.types t
        JOIN sys.schemas s ON t.schema_id = s.schema_id
        JOIN sys.types bt ON bt.user_type_id = t.system_type_id
        WHERE t.is_user_defined = 1 AND t.is_table_type = 0
        ORDER BY s.name, t.name
        """
    )
    return [
        AliasTypeDescription(
            schema=schema,
            name=name,
            base_type=base_type,
            nullable=bool(is_null),
            kind="alias",
        )
        for schema, name, base_type, is_null in cur.fetchall()
    ]


def extract_table_types(conn: pyodbc.Connection) -> list[TableTypeDescription]:
    cur = conn.cursor()
    cur.execute(
        """
        SELECT s.name, tt.name, tt.type_table_object_id
        FROM sys.table_types tt
        JOIN sys.schemas s ON tt.schema_id = s.schema_id
        WHERE tt.is_user_defined = 1
        ORDER BY s.name, tt.name
        """
    )
    table_types: list[TableTypeDescription] = []
    for schema, name, obj_id in cur.fetchall():
        columns = _extract_columns(conn, obj_id)
        table_types.append(
            TableTypeDescription(
                schema=schema,
                name=name,
                columns=columns,
            )
        )
    return table_types
