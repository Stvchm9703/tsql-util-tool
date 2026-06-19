# Issue Tracker — Prisma schema generation

## Task: TaskB_Prisma_Type_Map / integration

### Problem

The spec §6 type-mapping table is keyed on T-SQL *source* spellings (e.g. `int`,
`decimal`, `timestamp`). However, `parse_directory` canonicalizes column types via
sqlglot before they reach the mapper, so the actual `Column.data_type` values are
canonical aliases: `int` arrives as `INTEGER`, `decimal` as `NUMERIC`, `timestamp`
as `ROWVERSION`, `real`/`text`/`ntext` collapse to `FLOAT`/`VARCHAR(MAX)`.

Most aliases already lowercase to an existing key (`bigint`, `nvarchar`, `datetime2`,
`numeric`, `rowversion`, …). The one alias with no matching key was `INTEGER` (base
`integer`), which fell through to the unknown-type fallback (`String` +
`/// TODO: unmapped type INTEGER`). That broke core behavior: integer PKs lost
`@id`/`@default(autoincrement())` because autoincrement is gated on `Int`/`BigInt`.

### Affected Tests

- tests/prisma/test_type_map.py (added `INTEGER`/`integer` cases)
- End-to-end CLI smoke against tests/fixtures/ddl

### Resolution

Added `integer` -> `Int` alias to `_SCALAR_ONLY` in `type_map.py`, with a comment
documenting the parser-canonicalization reason. Verified via smoke test that
`model Users { Id Int @id ... }` now renders correctly.

### Residual (accepted, out of scope)

- `real` -> `FLOAT` and `text`/`ntext` -> `VARCHAR(MAX)` are collapsed by sqlglot at
  parse time, so the spec's `@db.Real` / `@db.Text` / `@db.NText` native attrs cannot
  be recovered from parsed data. The unit-level mapping for these source spellings is
  still correct per §6; only the upstream canonicalization erases the distinction.
