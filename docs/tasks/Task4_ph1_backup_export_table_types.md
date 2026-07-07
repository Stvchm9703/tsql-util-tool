# Task 4.ph1 — Backup: export table (TVP) types

## Objective

`backup` currently exports only alias types (`extract_alias_types`,
`sys.types WHERE is_table_type = 0`) so snapshot dirs have no `types/` entries for
TVPs. Add a table-type extractor and wire it into `cli.backup` so each user-defined
table type is written to the snapshot via the already-existing (but unused)
`writer.write_table_type`. This is the foundational task: every downstream change
(type diffing, the 5-step swap, and datasync's column awareness) assumes TVP types
land in the snapshot. Plan section 1.

**No dependencies.** Foundational — Phase 1.

---

## Target Files

### Modify
- `src/tsql_util/backup/ddl_extractor.py` (add `extract_table_types`)
- `src/tsql_util/cli.py` (`backup`, currently `extract_alias_types` at line 289,
  `expand_views` list at line 294)

### Create
- `tests/backup/test_ddl_extractor_table_types.py` (fake-cursor unit test, if practical)

---

## Required Public APIs

```python
def extract_table_types(conn: pyodbc.Connection) -> list[TableTypeDescription]: ...
```

`TableTypeDescription` already exists in `src/tsql_util/schema/type_.py`.

---

## Required Behaviors

- Query `sys.table_types tt JOIN sys.schemas s ON tt.schema_id = s.schema_id
  WHERE tt.is_user_defined = 1`; build each type's columns via the existing
  `_extract_columns(conn, tt.type_table_object_id)` (`ddl_extractor.py:59`).
- Reuse `_format_type` (`ddl_extractor.py:115`) for column types — do not reimplement.
- In `cli.backup`: call `extract_table_types(conn)` alongside `extract_alias_types`,
  write each via existing `writer.write_table_type` (`describe/writer.py:278`),
  include the table types in the progress total, the `expand_views` input list
  (cli.py:294), and the backup result rows.

## Implementation Constraints

- Mirror the shape/style of `extract_alias_types` (`ddl_extractor.py:473`).
- Do not touch the diff pipeline or the reader (`read_type` already handles both
  alias and table types, `reader.py:198`).
- Follow `.claude/rules/workflow.md` (codegraph first, complete solution, run scoped
  tests once).

---

## Steps
- [ ] Implement `extract_table_types` in `ddl_extractor.py`.
- [ ] Wire into `cli.backup`: progress total, write, expand_views list, result rows.
- [ ] Add a fake-cursor unit test for `extract_table_types` (extractors are currently
      untested — keep it minimal but real).
- [ ] Run `uv run pytest tests/backup` green, then full suite.

## Expected Tests
- `extract_table_types` returns one `TableTypeDescription` per fake `sys.table_types`
  row with columns populated from `_extract_columns`.
- (Optional) `cli.backup` writes `types/*.toml` for a TVP given a fake connection.

## Suggested Commit
```bash
git commit -m "feat(backup): export user-defined table (TVP) types to snapshots"
```
