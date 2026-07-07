# Task 4.ph2 — Diff: ALTER VIEW for changed views + GO batch separators

## Objective

Changed views are currently emitted as top-of-script `DROP VIEW` + bottom-of-script
`CREATE VIEW`; they should be in-place `ALTER VIEW` like routines already do. Also,
30+ consecutive `CREATE VIEW` statements are emitted in a single batch, which SQL
Server rejects (module bodies must be alone in a batch). Emit `GO` after every
module-body statement. Plan section 3.

**No code dependencies.** Runs in parallel with
`Task4_ph2_diff_suppress_autoname_constraints`. This is the sql_emitter task that
must land **before** `Task4_ph3_diff_type_diffing` (both edit `sql_emitter.py`).
Phase 2.

---

## Target Files

### Modify
- `src/tsql_util/diff/sql_emitter.py` (`_is_routine` at line 144 → rename/extend to
  `_supports_alter`; `_alter_object` at line 151; `ObjectReplaced` branch of
  `emit_sql` at line 228; `ObjectReplaced` defined in `diff/object_diff.py:25`)

### Modify (tests)
- `tests/diff/test_sql_emitter.py`

---

## Required Behaviors

- Extend the in-place-ALTER path so `ViewDescription` is also handled: rename
  `_is_routine` → `_supports_alter` and include views. View bodies are canonical
  `CREATE VIEW …`, so `_alter_object` (`CREATE`→`ALTER` on first keyword) works
  unchanged.
- Emit `GO` after **every** module-body statement (CREATE/ALTER VIEW/PROCEDURE/
  FUNCTION) so each is alone in its batch. `split_batches`
  (`parse/sqlglot_facade.py:12`) already splits on line-anchored `GO`, so
  `migrate up` runs the output unchanged.

## Implementation Constraints

- Do not change ordering of non-module statements beyond adding `GO` separators.
- Keep the rename consistent across all call sites of `_is_routine`.
- Follow `.claude/rules/workflow.md`.

---

## Steps
- [ ] Rename `_is_routine` → `_supports_alter`, add `ViewDescription`.
- [ ] Route changed views through the ALTER path in `emit_sql`.
- [ ] Emit `GO` after each module-body statement.
- [ ] Add/adjust tests for ALTER VIEW output and GO separators; confirm
      `split_batches` yields one module per batch.
- [ ] Run `uv run pytest tests/diff/test_sql_emitter.py` green, then full suite.

## Expected Tests
- `test_changed_view_emits_alter_view`
- `test_module_bodies_get_go_separators`
- `test_split_batches_yields_single_module_per_batch`

## Suggested Commit
```bash
git commit -m "fix(diff): ALTER VIEW for changed views and GO after module bodies"
```
