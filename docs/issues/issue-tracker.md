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

## Task: Task4_ph6 — Gate verification (data-sync-migration feature)

### Finding: emitted `CREATE VIEW` body can reference a name other than the object it defines

Observed during the offline e2e diff
`samples/EPOS_DEV__260630_1808 -> samples/EPOS_SIT__260630_1808` (2026-07-08).

The SIT snapshot contains `views/dbo.vw_CurrentProductPrices_260504bak.toml`, whose
object identity is `name = "vw_CurrentProductPrices_260504bak"` but whose stored
`body` begins `CREATE VIEW [dbo].[vw_CurrentProductPrices] as …` — i.e. a backup view
was created in the live DB without renaming the `CREATE VIEW` inside the body. Because
that object exists only in SIT, `build_changes` correctly classifies it as
`ObjectAdded` and the emitter writes its body verbatim. The result: the migration
script both `ALTER VIEW [dbo].[vw_CurrentProductPrices]` (line ~64, the genuine change)
**and** `CREATE VIEW [dbo].[vw_CurrentProductPrices]` (line ~451, the bak object's
mis-named body), which would fail / clobber when applied to a live DB.

### Root cause / scope

This is a **source-data quirk**, not a defect in the ph2–ph4 diff/emitter work: the
tool faithfully reproduces the body captured from the database. The diff correctly
identifies the objects; the emitter does not (and by design should not, outside the
type-swap path) rewrite object names inside stored module bodies.

### Status: filed, not patched

Per the ph6 protocol, verification findings are filed rather than silently patched.
Options for follow-up (not in this feature's scope): (a) clean up the mis-named backup
view in the source DBs; (b) add a lint/warning in `backup` when a module body's
`CREATE <kind> [schema].[name]` disagrees with the object's catalog name. Everything
else in the offline e2e diff verified clean (no one-sided auto-hash constraint noise,
changed views emit `ALTER VIEW` + `GO`, 22 clean `split_batches` batches). No type
diffs exercised — neither snapshot has a `types/` dir (both predate the ph1 TVP export).
