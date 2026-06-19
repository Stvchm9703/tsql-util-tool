# Task C — Prisma mapper (build_prisma_schema)

## Objective

Implement the mapping rules that turn parsed description dataclasses into the
intermediate `PrismaSchema` AST. This is where all field/block rules from §7–§10 and
naming/sanitization §8 live. Mirrors `diff/object_diff.py` (rules) vs `sql_emitter.py`
(formatting). Spec §7, §8, §9, §10.

---

## Target Files

### Create

- src/tsql_util/prisma/mapper.py
- tests/prisma/test_mapper.py

### Depends on

- Task A (`model.py`), Task B (`type_map.py`).

---

## Required Public APIs

```python
def build_prisma_schema(
    tables: list[TableDescription],
    views: list[ViewDescription],
    table_types: list[TableTypeDescription],
    indexes: list[IndexDescription],
) -> PrismaSchema: ...
```

---

## Source dataclass fields (authoritative — do NOT guess)

- `TableDescription(schema, name, columns: list[Column], constraints: list[Constraint], dependencies_references)`
- `ViewDescription(schema, name, body, columns: list[str], dependencies_references)`
- `TableTypeDescription(schema, name, columns: list[Column], kind="table", dependencies_references)`
- `IndexDescription(schema, table, name, unique, clustered, columns: list[IndexColumn(name, direction)], include, filter)`
- `Column(name, data_type, nullable, default, identity: Identity|None, computed: str|None, check, is_clustered)`
- `Constraint(type: ConstraintType, name, columns: list[str], clustered, fk: ForeignKeyRef|None, expression)`
- `ConstraintType.{PRIMARY_KEY, UNIQUE, FOREIGN_KEY, CHECK, DEFAULT}`
- `ForeignKeyRef(ref_schema, ref_table, ref_columns, on_delete, on_update)`
- `Identity(seed, increment)`

Indexes belong to a table via `(index.schema, index.table)`. Match index.table to
table.name within the same schema.

---

## Required Behaviors (§7 field rules)

For each table Column -> PrismaField:

- type: `(scalar, native) = map_type(col.data_type)`; field `type = scalar`;
  if native is not None append it to `attrs`. If `type_map.is_known(col.data_type)` is
  False, set field `doc = "TODO: unmapped type <col.data_type>"`.
- optional: `col.nullable`, BUT primary-key columns are forced non-optional.
- identity: if `col.identity is not None` and scalar in {Int, BigInt}, append
  `@default(autoincrement())`.
- default (`col.default`), only when not computed and not identity:
  - `getdate()`/`sysdatetime()`/`getutcdate()` (case-insensitive, ignore surrounding
    parens/whitespace) -> `@default(now())`.
  - integer literal -> `@default(<n>)`; for a Boolean field a bit `(1)`/`1` ->
    `@default(true)`, `(0)`/`0` -> `@default(false)`.
  - quoted string literal (`'x'` or `("x")`) -> `@default("x")` (unquoted, Prisma quotes).
  - anything else -> `@default(dbgenerated("<raw expr>"))`.
- computed (`col.computed`): field gets `doc = "computed: <expr>"`; NO `@default`.
- FK: for each FOREIGN_KEY constraint, the FK column field gets an appended doc-comment
  `FK -> <ref_schema>.<ref_table>(<ref_cols joined by ,>)`. Columns stay scalar; no `@relation`.

Primary key (§7):
- single-column PK -> `@id` on that field's attrs.
- composite PK -> block attr `@@id([colA, colB])` using the (sanitized) field names.

Unique (§7) — UNIQUE constraint OR unique index:
- single column -> `@unique` on the field.
- composite -> block attr `@@unique([...])`.
- DEDUP: a UNIQUE constraint and a unique index over the SAME column set produce ONE
  marker, keyed by the sorted column tuple. Build a set of unique column-tuples from
  both sources before emitting.

Index (§7) — non-unique IndexDescription -> block attr `@@index([...])`.

Block-attr list MUST be assembled so the emitter can order them
`@@id -> @@unique -> @@index -> @@map -> @@schema` (you may store them already in that
order, or tag them; emitter Task D enforces ordering — coordinate via plain strings
that start with `@@id`/`@@unique`/`@@index`/`@@map`/`@@schema`).

Every model/view block gets `@@schema("<schema>")` appended to block_attrs (§5, §8).

---

## Naming & sanitization (§8)

- Valid identifier: matches `^[A-Za-z_][A-Za-z0-9_]*$` AND not a Prisma reserved word.
  Maintain a small reserved-word set (at minimum: model, view, type, enum, datasource,
  generator, true, false, null, Int, String, Boolean, Float, Decimal, DateTime, Bytes,
  BigInt, Json — plus block keywords). Keep it conservative.
- Valid -> name used verbatim; `db_name = None`; no `@map`/`@@map`.
- Invalid -> sanitize: replace each invalid char with `_`; if starts with a digit prefix `_`.
  Set `db_name = <original>`. Field-level -> emitter adds `@map("<original>")`;
  model-level -> append block attr `@@map("<original table name>")`. (Store db_name on
  the model/field; the emitter renders the @map/@@map from db_name. For block-level,
  ALSO append the `@@map(...)` string here so ordering is uniform — choose ONE approach
  and document it in a code comment so Task D matches.)

RECOMMENDED single approach to avoid double-emitting: the MAPPER sets `db_name` on
fields and models; the EMITTER renders `@map`/`@@map` from `db_name`. Do NOT also push
`@@map` into block_attrs. Block_attrs holds only @@id/@@unique/@@index/@@schema. The
emitter inserts `@@map` (from model.db_name) in the correct ordering slot.

---

## Views (§9) & Table types (§10)

- Each ViewDescription -> PrismaModel with `is_view=True`. Every field from
  `view.columns` (list[str]) -> `PrismaField(type="String", optional=True,
  doc="TODO: verify type")`. Block `doc =` the §9 header:
  `view: fields are name-only placeholders; add @id/@unique and real types before use`.
  `@@schema` applied. These views set `schema.emit_views = True`.
- Each TableTypeDescription -> PrismaModel (`is_view=False`) built from its `columns`
  exactly like a table (it has full Column data) but with NO constraints/PK/index
  handling required (table types carry only columns here). Block `doc =`
  `table type (informational; not a real table)`. `@@schema` applied.

---

## Schema-level aggregation (§5)

- `schema.schemas` = sorted unique set of `obj.schema` over all emitted tables, views,
  table types.
- `schema.datasource` carries provider `sqlserver`, url `env("DATABASE_URL")`, and the
  schemas list (emitter formats). `schema.generator` carries provider `prisma-client-js`
  and previewFeatures = ["multiSchema"] plus ["views"] when emit_views.
- `schema.emit_views` True iff >= 1 view emitted.

---

## Implementation Constraints

- Import `map_type`/`is_known` from `tsql_util.prisma.type_map`; dataclasses from
  `tsql_util.prisma.model`; source descriptions from `tsql_util.schema`.
- Pure function; deterministic ordering (preserve column order; sort schemas).
- No file I/O.

---

## Steps

- [ ] Implement `build_prisma_schema` with all §7–§10 rules.
- [ ] Write `tests/prisma/test_mapper.py` per §12 (see below).
- [ ] Run `uv run pytest -q tests/prisma/test_mapper.py`.
- [ ] Mark TaskC complete in TASKS.md.

---

## Expected Tests (§12)

- single & composite PK (`@id` vs `@@id`), PK column forced non-optional.
- identity -> `@default(autoincrement())`.
- unique constraint vs unique index; the dedup (same column set -> one marker).
- non-unique index -> `@@index`.
- default variants: now(), int, bool true/false, string literal, dbgenerated fallback.
- computed column -> `computed:` doc, no @default.
- FK -> `FK -> schema.table(cols)` doc on the field.
- name sanitization sets db_name on field and model.
- `@@schema` present on every block.
- `schemas` aggregation sorted-unique.
- view placeholder fields (String?, TODO doc); emit_views flips True.
- table-type model built from columns with informational doc.

---

## Suggested Commit

```bash
git commit -m "feat(prisma): mapping rules build_prisma_schema (mapper.py)"
```
