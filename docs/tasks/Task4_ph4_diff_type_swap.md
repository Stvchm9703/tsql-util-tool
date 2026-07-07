# Task 4.ph4 — Diff: 5-step type swap for changed types with dependent routines

## Objective

`DROP TYPE` fails while procedures/functions reference the type. For a `TypeReplaced`
whose type is referenced by dependent routines, replace the plain DROP+CREATE with a
5-step swap that re-points dependents through a temporary type name so the drop
succeeds. Plan section 5.

**Depends on:** `Task4_ph3_diff_type_diffing` (`TypeReplaced`, `build_changes` type
wiring, and the emitter type helpers must exist first). Phase 4.

---

## Target Files

### Modify
- `src/tsql_util/diff/pipeline.py` (`build_changes` at line 15 — intercept
  `TypeReplaced`)
- `src/tsql_util/diff/sql_emitter.py` (`emit_sql` at line 228 — render the swap block;
  dedupe swapped routines out of generic `ObjectReplaced`)

### Create / Modify (types + tests)
- `TypeSwap(before, after, dependents)` record (in `type_diff.py` or `pipeline.py`)
- `tests/diff/test_sql_emitter.py`, `tests/diff/test_pipeline.py`

---

## Required Behaviors

- In `build_changes`, for each `TypeReplaced`, find dependent routines: procedures/
  functions (source set ∪ target set) whose `parameters[].data_type` or body
  references the type name (word-boundary match on `schema.name` **and** bare
  `name`). If dependents exist, replace `TypeReplaced` with
  `TypeSwap(before, after, dependents)`.
- Emitter renders one contiguous **GO-separated** block:
  1. `CREATE TYPE [s].[<name>__migtmp]` with the **new** definition;
  2. `ALTER PROC/FUNCTION` for each dependent, body rewritten so the type name →
     `<name>__migtmp`;
  3. `DROP TYPE [s].[name];`
  4. `CREATE TYPE [s].[name]` with the new definition;
  5. `ALTER PROC/FUNCTION` for each dependent with its **final** body (target body if
     the routine also changed, else source body) referencing the original name.
- Routines covered by step 5 are **deduped out** of the generic `ObjectReplaced`
  emission.
- Block placement: **after constraint adds, before generic creates**.

## Implementation Constraints

- Reuse the `_create_type` emitter helper from `Task4_ph3`; only the swap wrapping is
  new.
- Word-boundary matching must not false-match a longer identifier containing the
  type name as a substring.
- Follow `.claude/rules/workflow.md`.

---

## Steps
- [ ] Add `TypeSwap` record + dependent-routine detection in `build_changes`.
- [ ] Emit the 5-step GO-separated block in `emit_sql`; dedupe step-5 routines.
- [ ] Place the block after constraint adds, before generic creates.
- [ ] Extend `test_sql_emitter.py` (swap block) and `test_pipeline.py` (dedupe).
- [ ] Run `uv run pytest tests/diff` green, then full suite.

## Expected Tests
- `test_type_replaced_with_dependents_becomes_swap`
- `test_type_replaced_without_dependents_stays_drop_create`
- `test_swap_block_five_steps_go_separated`
- `test_dependent_routine_deduped_from_object_replaced`

## Suggested Commit
```bash
git commit -m "feat(diff): 5-step type swap for changed types with dependent routines"
```
