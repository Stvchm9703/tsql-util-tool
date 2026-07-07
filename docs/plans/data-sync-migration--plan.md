# Fix backup/diff pipeline + add type handling & data sync

## Context

The DEV→SIT snapshot/diff workflow (`backup` → `backup` → `diff`) produces broken or incomplete migrations:

1. **`backup` never exports TVP table types** — `cli.py:289` only calls `extract_alias_types` (`sys.types WHERE is_table_type = 0`); there is no table-type extractor, so snapshot dirs (e.g. `samples/EPOS_DEV__260630_1808/`) have no `types/` directory at all.
2. **Diff churns on auto-named constraints** — one-sided constraints with SQL Server auto-generated hash names (`FK__ReceiptRe__Print__53AD53A4`, `PK__CashAdju__3214EC0712EA803B`) fill the migration with DROP/ADD noise (see `samples_diff/mig__260630_1808.sql:52-72`). **Decision (user): suppress diffs for constraints whose names match the auto-name pattern.**
3. **Changed views are DROP+CREATE** — `emit_sql` puts `DROP VIEW` at the top and `CREATE VIEW` at the bottom of the script; should be in-place `ALTER VIEW` (routines already do this via `_alter_object`).
4. **Types are never diffed** — `DescriptionSet.types` is loaded but neither `cli.diff` nor `pipeline.build_changes` diffs it; changed TVP types need `DROP TYPE` + `CREATE TYPE`.
5. **`DROP TYPE` fails while procs/functions reference the type** — needs the 5-step swap: create tmp type → re-point dependent routines → drop old type → recreate original name → re-point routines back.
6. **Data sync for system-parameter/user-config tables.** Decisions (user): source = snapshot CSVs from `backup`; apply mode = MERGE **upsert only** (no delete); match key = **always explicit `key_columns` in config** (error if missing); delivery = **separate command** `tsql-util datasync SOURCE TARGET -o file.sql`.

Key existing pieces to reuse: `_extract_columns` / `_format_type` (`backup/ddl_extractor.py`), `writer.write_table_type` (`describe/writer.py:278`, already exists, unused by backup), `reader.read_type`, `_alter_object` / `_col_type_fragment` (`diff/sql_emitter.py`), `build_changes` (`diff/pipeline.py`), `split_batches` (`parse/sqlglot_facade.py` — splits on line-anchored `GO`, so the migrate runner already supports GO-separated output).

## Changes

### 1. Backup: export table (TVP) types — `src/tsql_util/backup/ddl_extractor.py`, `src/tsql_util/cli.py`

- Add `extract_table_types(conn) -> list[TableTypeDescription]`: query `sys.table_types tt JOIN sys.schemas s ON tt.schema_id = s.schema_id WHERE tt.is_user_defined = 1`, columns via existing `_extract_columns(conn, tt.type_table_object_id)`.
- In `cli.backup`: call it alongside `extract_alias_types`, write each via existing `writer.write_table_type`, include in the progress total, the `expand_views` input list, and the backup result rows.

### 2. Diff: ignore auto-hash-named constraint diffs — `src/tsql_util/diff/table_diff.py`

- Add `_AUTO_NAME_RE = re.compile(r"^(PK|FK|UQ|DF|CK)__.+__[0-9A-Fa-f]{8}$")`.
- In `diff_tables`, when a constraint exists on only one side **and** its name matches the pattern, emit no `ConstraintDropped`/`ConstraintAdded`. (Structurally-equal pairs with differing hash names are already suppressed by `_structural_key`.)

### 3. Diff: `ALTER VIEW` for changed views — `src/tsql_util/diff/sql_emitter.py`

- In the `ObjectReplaced` branch, extend the in-place-ALTER path (`_is_routine` → rename to `_supports_alter`) to include `ViewDescription`; bodies are canonical `CREATE VIEW …`, so `_alter_object` (`CREATE`→`ALTER` on first keyword) works unchanged.
- Emit `GO` after every module-body statement (CREATE/ALTER VIEW/PROCEDURE/FUNCTION) — SQL Server requires these to be alone in a batch; today's output with 30+ consecutive `CREATE VIEW`s in one batch cannot run in SSMS/sqlcmd. `split_batches` already handles `GO` for `migrate up`.

### 4. Diff: type diffing with DROP/CREATE — new `src/tsql_util/diff/type_diff.py` + emitter

- `TypeAdded` / `TypeDropped` / `TypeReplaced` dataclasses; `diff_types(a, b)` comparing alias types by `(base_type, nullable)` and table types by column list.
- Emitter: `_create_type` — alias: `CREATE TYPE [s].[n] FROM <base> [NOT NULL];`; table: `CREATE TYPE [s].[n] AS TABLE (…)` reusing `_col_type_fragment`. `_drop_type` → `DROP TYPE [s].[n];`.
- Ordering in `emit_sql`: type drops after object drops (dependent routines must drop first); type creates before object creates (routines may reference new types).
- Wire types into `build_changes` (`diff/pipeline.py`) and refactor `cli.diff` to call `build_changes` instead of duplicating it — both `diff` and `migrate new --from-*` gain type support in one place.

### 5. Diff: 5-step type swap for changed types with dependent routines — `pipeline.py` + `sql_emitter.py`

- In `build_changes`, for each `TypeReplaced`, find dependent routines: procedures/functions (source set ∪ target set) whose `parameters[].data_type` or body references the type name (word-boundary match on `schema.name` and bare `name`).
- If dependents exist, replace `TypeReplaced` with a `TypeSwap(before, after, dependents)` record. Emitter renders one contiguous GO-separated block:
  1. `CREATE TYPE [s].[<name>__migtmp]` with the **new** definition;
  2. `ALTER PROC/FUNCTION` for each dependent, body with the type name rewritten to `<name>__migtmp`;
  3. `DROP TYPE [s].[name];`
  4. `CREATE TYPE [s].[name]` with the new definition;
  5. `ALTER PROC/FUNCTION` for each dependent with its final body (target body if the routine also changed, else source body) referencing the original name.
- Routines covered by step 5 are deduped out of the generic `ObjectReplaced` emission. Block placement: after constraint adds, before generic creates.

### 6. Data sync: `datasync` command + design doc

- **Config** — extend `migrate.toml` (`migrate/config.py`) with:
  ```toml
  [[data_sync.tables]]
  table = "dbo.SystemParameter"
  key_columns = ["ParamName"]      # required; error if missing/empty
  ```
- **New module `src/tsql_util/datasync/`** reading snapshot CSVs (`data/<schema>.<name>.csv`, header row, `__NULL__` sentinel, bytes base64 — see `backup/data_dumper.py`):
  - Load source (current) and target (desired) CSVs per configured table; match rows on `key_columns`.
  - Upsert-only MERGE per table: `MERGE [s].[t] AS tgt USING (VALUES …) AS src(cols…) ON <key cols> WHEN MATCHED AND <any col differs> THEN UPDATE … WHEN NOT MATCHED THEN INSERT …;` — no `WHEN NOT MATCHED BY SOURCE` clause. Literal quoting: `'` doubled; `__NULL__` → `NULL`; use the table description from the target dir for column awareness; `SET IDENTITY_INSERT ON/OFF` around the MERGE when the key/insert includes an identity column.
- **CLI**: `tsql-util datasync SOURCE TARGET -o out.sql -C/--project <dir>` (config from the project's `migrate.toml`; exit 1 if no `[data_sync]` tables configured or a table lacks `key_columns`/its CSV).
- **Doc**: `docs/data-sync-plan.md` — usage, mechanics, config reference, limitations (no deletes, explicit keys, identity caveats).

## Tests

Extend existing suites (`tests/diff/`, `tests/describe/`): auto-name suppression in `test_table_diff.py`; new `test_type_diff.py`; `test_sql_emitter.py` for ALTER VIEW, GO separators, create/drop type, and the 5-step swap block; `test_pipeline.py` for types + dedupe; new `tests/datasync/` with tmp CSV fixtures (upsert-only, NULL sentinel, quoting, missing-key error). A fake-cursor unit test for `extract_table_types` if practical (extractors currently untested).

## Verification

1. `uv run pytest` — full suite green.
2. Offline end-to-end (no DB needed): `uv run tsql-util diff samples/EPOS_DEV__260630_1808 samples/EPOS_SIT__260630_1808 -o /tmp/mig_check.sql` — confirm: no one-sided `FK__…__hash` DROP/ADD noise, changed views emitted as `ALTER VIEW` with `GO`, script batches cleanly via `split_batches`.
3. `datasync` end-to-end against the two existing snapshot dirs with a `[data_sync]` entry for a small config table.
4. Live-DB checks (`backup` now writes `types/*.toml` for TVPs; running the migration) are left to you, since they need the EPOS_DEV/SIT connections.
