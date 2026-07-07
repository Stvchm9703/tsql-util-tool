# Task 4.ph5 — Data sync: `datasync` command + design doc

## Objective

Add a separate `datasync` command that generates an upsert-only MERGE script to sync
system-parameter / user-config tables from snapshot CSVs. Per the user's decisions:
source = snapshot CSVs from `backup`; apply mode = MERGE **upsert only** (no delete);
match key = **always explicit `key_columns` in config** (error if missing); delivery =
separate command `tsql-util datasync SOURCE TARGET -o file.sql`. Plan section 6.

**Depends on:** `Task4_ph1_backup_export_table_types` (snapshot layout / type
awareness). Otherwise independent of the diff-pipeline tasks — Phase 5 (may run in
parallel with Phases 2–4).

---

## Target Files

### Create
- `src/tsql_util/datasync/` (new module; MERGE builder + CSV loader)
- `tests/datasync/` (tmp-CSV fixtures)
- `docs/data-sync-plan.md` (design doc)

### Modify
- `src/tsql_util/migrate/config.py` (add `[[data_sync.tables]]`)
- `src/tsql_util/cli.py` (new `datasync` command)

---

## Required Behaviors

- **Config** — extend `migrate.toml` (`migrate/config.py`):
  ```toml
  [[data_sync.tables]]
  table = "dbo.SystemParameter"
  key_columns = ["ParamName"]   # required; error if missing/empty
  ```
- **CSV loading** — read snapshot CSVs `data/<schema>.<name>.csv` (header row,
  `__NULL__` sentinel, bytes base64 — see `backup/data_dumper.py`). Load source
  (current) and target (desired) per configured table; match rows on `key_columns`.
- **Upsert-only MERGE per table**:
  `MERGE [s].[t] AS tgt USING (VALUES …) AS src(cols…) ON <key cols>
   WHEN MATCHED AND <any col differs> THEN UPDATE …
   WHEN NOT MATCHED THEN INSERT …;` — **no** `WHEN NOT MATCHED BY SOURCE` clause.
  - Literal quoting: `'` doubled; `__NULL__` → `NULL`.
  - Use the table description from the **target** dir for column awareness.
  - `SET IDENTITY_INSERT [s].[t] ON/OFF` around the MERGE when the key/insert includes
    an identity column.
- **CLI**: `tsql-util datasync SOURCE TARGET -o out.sql -C/--project <dir>` (config
  from the project's `migrate.toml`). Exit 1 if no `[data_sync]` tables configured, or
  a table lacks `key_columns` or its CSV.
- **Doc** `docs/data-sync-plan.md`: usage, mechanics, config reference, limitations
  (no deletes, explicit keys, identity caveats).

## Implementation Constraints

- Read the existing CSV conventions from `backup/data_dumper.py` — reuse the same
  `__NULL__` / base64 handling; do not invent a new format.
- MERGE is upsert-only by explicit decision — do NOT add delete/`BY SOURCE` handling.
- Follow `.claude/rules/workflow.md`.

---

## Steps
- [ ] Extend `migrate/config.py` with `data_sync.tables` (+ validation).
- [ ] Implement `datasync/` CSV loader + MERGE builder.
- [ ] Add the `datasync` CLI command with `-o` / `-C`.
- [ ] Write `docs/data-sync-plan.md`.
- [ ] Add `tests/datasync/` with tmp-CSV fixtures.
- [ ] Run `uv run pytest tests/datasync` green, then full suite.

## Expected Tests
- upsert-only MERGE shape (no `BY SOURCE`)
- `__NULL__` sentinel → `NULL`
- single-quote doubling in literals
- identity column → `SET IDENTITY_INSERT ON/OFF` wrapping
- missing `key_columns` → error / exit 1
- missing CSV or no `[data_sync]` tables → exit 1

## Suggested Commit
```bash
git commit -m "feat(datasync): upsert-only MERGE sync command from snapshot CSVs"
```
