"""Mapping rules: parsed T-SQL descriptions -> Prisma intermediate AST.

All field/block rules from spec §7–§10 and naming/sanitization §8 live here.
Mirrors ``diff/object_diff.py`` (rules) versus ``diff/sql_emitter.py`` (formatting):
this module never produces text, only the ``PrismaSchema`` AST.

Naming convention shared with the emitter (§8):
- The mapper sets ``db_name`` on fields and models when the original DB identifier
  is not a valid Prisma identifier. The EMITTER renders ``@map``/``@@map`` from
  ``db_name``. ``block_attrs`` therefore holds only ``@@id``/``@@unique``/``@@index``/
  ``@@schema`` strings — never ``@@map``.
"""

from __future__ import annotations

import re

from tsql_util.prisma.model import PrismaField, PrismaModel, PrismaSchema
from tsql_util.prisma.type_map import is_known, map_type
from tsql_util.schema.base import Column, Constraint, ConstraintType
from tsql_util.schema.index import IndexDescription
from tsql_util.schema.table import TableDescription
from tsql_util.schema.type_ import TableTypeDescription
from tsql_util.schema.view import ViewDescription

_VALID_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

# Conservative Prisma reserved-word set (keywords + scalar type names + literals).
_RESERVED: frozenset[str] = frozenset(
    {
        "model",
        "view",
        "type",
        "enum",
        "datasource",
        "generator",
        "true",
        "false",
        "null",
        "Int",
        "BigInt",
        "String",
        "Boolean",
        "Float",
        "Decimal",
        "DateTime",
        "Bytes",
        "Json",
    }
)

_NOW_FUNCS = {"getdate", "sysdatetime", "getutcdate"}


def _is_valid_identifier(name: str) -> bool:
    return bool(_VALID_IDENT.match(name)) and name not in _RESERVED


def _sanitize(name: str) -> str:
    s = re.sub(r"[^A-Za-z0-9_]", "_", name)
    if s and s[0].isdigit():
        s = "_" + s
    return s or "_"


def _ident(name: str) -> tuple[str, str | None]:
    """Return ``(prisma_identifier, db_name_or_None)`` for a raw DB name."""
    if _is_valid_identifier(name):
        return name, None
    return _sanitize(name), name


def _strip_wrapping_parens(expr: str) -> str:
    e = expr.strip()
    while e.startswith("(") and e.endswith(")"):
        inner = e[1:-1].strip()
        # Only strip if the parens are balanced wrappers around the whole expr.
        depth = 0
        ok = True
        for i, ch in enumerate(inner):
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth < 0:
                    ok = False
                    break
        if not ok or depth != 0:
            break
        e = inner
    return e


def _default_attr(default: str, scalar: str) -> str:
    """Translate a T-SQL default expression into a Prisma ``@default(...)`` (§7)."""
    raw = default.strip()
    inner = _strip_wrapping_parens(raw)

    # Date/time "now" functions, e.g. getdate(), (getdate()), sysdatetime()
    fn = inner.lower().rstrip(")").rstrip("(").strip()
    fn = re.sub(r"\(\s*\)$", "", inner.lower()).strip()
    if fn in _NOW_FUNCS:
        return "@default(now())"

    # Quoted string literal: 'x' or N'x'
    m = re.match(r"^[nN]?'(.*)'$", inner, re.DOTALL)
    if m:
        text = m.group(1).replace("''", "'")
        escaped = text.replace("\\", "\\\\").replace('"', '\\"')
        return f'@default("{escaped}")'

    # Integer literal
    if re.match(r"^[+-]?\d+$", inner):
        if scalar == "Boolean":
            return "@default(true)" if int(inner) != 0 else "@default(false)"
        return f"@default({inner})"

    # Fallback — database-generated expression (use the raw, unwrapped-once form).
    escaped = inner.replace("\\", "\\\\").replace('"', '\\"')
    return f'@default(dbgenerated("{escaped}"))'


def _column_to_field(
    col: Column,
    *,
    is_pk: bool,
    is_single_unique: bool,
    fk_doc: str | None,
) -> PrismaField:
    scalar, native = map_type(col.data_type)
    name, db_name = _ident(col.name)

    attrs: list[str] = []
    docs: list[str] = []

    if is_pk:
        attrs.append("@id")

    if is_single_unique:
        attrs.append("@unique")

    is_identity = col.identity is not None and scalar in ("Int", "BigInt")
    if is_identity:
        attrs.append("@default(autoincrement())")

    if col.computed:
        docs.append(f"computed: {col.computed}")
    elif not is_identity and col.default is not None:
        attrs.append(_default_attr(col.default, scalar))

    if native is not None:
        attrs.append(native)

    if not is_known(col.data_type):
        docs.append(f"TODO: unmapped type {col.data_type}")

    if fk_doc:
        docs.append(fk_doc)

    optional = col.nullable and not is_pk

    return PrismaField(
        name=name,
        db_name=db_name,
        type=scalar,
        optional=optional,
        attrs=attrs,
        doc="; ".join(docs) if docs else None,
    )


def _pk_columns(constraints: list[Constraint]) -> list[str]:
    for c in constraints:
        if c.type == ConstraintType.PRIMARY_KEY:
            return list(c.columns)
    return []


def _fk_doc_by_column(constraints: list[Constraint]) -> dict[str, str]:
    """Map each FK column -> its ``FK -> schema.table(cols)`` doc string."""
    out: dict[str, str] = {}
    for c in constraints:
        if c.type == ConstraintType.FOREIGN_KEY and c.fk is not None:
            ref_cols = ",".join(c.fk.ref_columns)
            doc = f"FK -> {c.fk.ref_schema}.{c.fk.ref_table}({ref_cols})"
            for col in c.columns:
                out.setdefault(col, doc)
    return out


def _unique_col_sets(
    table: TableDescription, table_indexes: list[IndexDescription]
) -> list[list[str]]:
    """Distinct uniqueness column-sets from UNIQUE constraints + unique indexes (§7).

    Deduped by the sorted column tuple so a UNIQUE constraint and a unique index over
    the same columns yield a single marker. Preserves first-seen original ordering.
    """
    seen: set[tuple[str, ...]] = set()
    result: list[list[str]] = []

    def add(cols: list[str]) -> None:
        key = tuple(sorted(cols))
        if key and key not in seen:
            seen.add(key)
            result.append(list(cols))

    for c in table.constraints:
        if c.type == ConstraintType.UNIQUE:
            add(list(c.columns))
    for idx in table_indexes:
        if idx.unique:
            add([ic.name for ic in idx.columns])
    return result


def _field_name_for(col_name: str, columns: list[Column]) -> str:
    """Resolve the Prisma identifier used for ``col_name`` (matches field sanitization)."""
    for col in columns:
        if col.name == col_name:
            return _ident(col.name)[0]
    return _ident(col_name)[0]


def _table_to_model(
    table: TableDescription, indexes: list[IndexDescription]
) -> PrismaModel:
    table_indexes = [
        idx for idx in indexes if idx.schema == table.schema and idx.table == table.name
    ]

    pk_cols = _pk_columns(table.constraints)
    pk_set = set(pk_cols)
    unique_sets = _unique_col_sets(table, table_indexes)
    single_unique_cols = {s[0] for s in unique_sets if len(s) == 1}
    fk_docs = _fk_doc_by_column(table.constraints)

    fields: list[PrismaField] = []
    for col in table.columns:
        is_pk = len(pk_cols) == 1 and col.name in pk_set
        is_single_unique = col.name in single_unique_cols
        fields.append(
            _column_to_field(
                col,
                is_pk=is_pk,
                is_single_unique=is_single_unique,
                fk_doc=fk_docs.get(col.name),
            )
        )

    block_attrs: list[str] = []

    # Composite PK -> @@id([...])
    if len(pk_cols) > 1:
        names = [_field_name_for(c, table.columns) for c in pk_cols]
        block_attrs.append(f"@@id([{', '.join(names)}])")

    # Composite unique -> @@unique([...])
    for cols in unique_sets:
        if len(cols) > 1:
            names = [_field_name_for(c, table.columns) for c in cols]
            block_attrs.append(f"@@unique([{', '.join(names)}])")

    # Non-unique indexes -> @@index([...])
    for idx in table_indexes:
        if not idx.unique:
            names = [_field_name_for(ic.name, table.columns) for ic in idx.columns]
            block_attrs.append(f"@@index([{', '.join(names)}])")

    block_attrs.append(f'@@schema("{table.schema}")')

    name, db_name = _ident(table.name)
    return PrismaModel(
        name=name,
        db_name=db_name,
        fields=fields,
        block_attrs=block_attrs,
        schema=table.schema,
        is_view=False,
        doc=None,
    )


def _table_type_to_model(tt: TableTypeDescription) -> PrismaModel:
    fields = [
        _column_to_field(col, is_pk=False, is_single_unique=False, fk_doc=None)
        for col in tt.columns
    ]
    name, db_name = _ident(tt.name)
    return PrismaModel(
        name=name,
        db_name=db_name,
        fields=fields,
        block_attrs=[f'@@schema("{tt.schema}")'],
        schema=tt.schema,
        is_view=False,
        doc="table type (informational; not a real table)",
    )


def _view_to_model(view: ViewDescription) -> PrismaModel:
    fields: list[PrismaField] = []
    for col_name in view.columns:
        fname, db_name = _ident(col_name)
        fields.append(
            PrismaField(
                name=fname,
                db_name=db_name,
                type="String",
                optional=True,
                attrs=[],
                doc="TODO: verify type",
            )
        )
    name, db_name = _ident(view.name)
    return PrismaModel(
        name=name,
        db_name=db_name,
        fields=fields,
        block_attrs=[f'@@schema("{view.schema}")'],
        schema=view.schema,
        is_view=True,
        doc=(
            "view: fields are name-only placeholders; "
            "add @id/@unique and real types before use"
        ),
    )


def build_prisma_schema(
    tables: list[TableDescription],
    views: list[ViewDescription],
    table_types: list[TableTypeDescription],
    indexes: list[IndexDescription],
) -> PrismaSchema:
    """Build the intermediate ``PrismaSchema`` AST from parsed descriptions (§7–§10)."""
    models: list[PrismaModel] = []
    for table in tables:
        models.append(_table_to_model(table, indexes))
    for tt in table_types:
        models.append(_table_type_to_model(tt))

    view_models = [_view_to_model(v) for v in views]
    emit_views = len(view_models) > 0

    all_schemas = sorted(
        {m.schema for m in models} | {vm.schema for vm in view_models}
    )

    preview_features = ["multiSchema"]
    if emit_views:
        preview_features.append("views")

    datasource = {
        "provider": "sqlserver",
        "url": 'env("DATABASE_URL")',
        "schemas": all_schemas,
    }
    generator = {
        "provider": "prisma-client-js",
        "previewFeatures": preview_features,
    }

    return PrismaSchema(
        datasource=datasource,
        generator=generator,
        models=models,
        views=view_models,
        schemas=all_schemas,
        emit_views=emit_views,
    )
