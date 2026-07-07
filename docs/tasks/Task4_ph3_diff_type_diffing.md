# Task 4.ph3 — Diff: type diffing with DROP/CREATE + pipeline wiring

## Objective

`DescriptionSet.types` is loaded but neither `cli.diff` nor `pipeline.build_changes`
diffs it, so changed TVP/alias types are silently ignored. Add a type-diff module,
emitter support for CREATE/DROP TYPE, wire it into `build_changes`, and refactor
`cli.diff` to call `build_changes` (removing its duplicated diff logic) so both
`diff` and `migrate new --from-*` gain type support in one place. Plan section 4.

**Depends on:** `Task4_ph2_diff_alter_view_and_go` (same file `sql_emitter.py`; land
after to avoid conflicts) and `Task4_ph1_backup_export_table_types` (types must
exist in snapshots to be diffed). Phase 3.

---

## Target Files

### Create
- `src/tsql_util/diff/type_diff.py`
- `tests/diff/test_type_diff.py`

### Modify
- `src/tsql_util/diff/sql_emitter.py` (`_create_type`/`_drop_type`; ordering in
  `emit_sql` at line 228; reuse `_col_type_fragment` at line 26)
- `src/tsql_util/diff/pipeline.py` (`build_changes` at line 15)
- `src/tsql_util/cli.py` (`diff` at line 195 — refactor to call `build_changes`)

---

## Required Public APIs

```python
# diff/type_diff.py
@dataclass
class TypeAdded: ...
@dataclass
class TypeDropped: ...
@dataclass
class TypeReplaced: ...
def diff_types(a: list, b: list) -> list: ...
```

---

## Required Behaviors

- `diff_types(a, b)` compares **alias types** by `(base_type, nullable)` and
  **table types** by column list. Emit `TypeAdded` / `TypeDropped` / `TypeReplaced`.
- Emitter:
  - `_create_type` — alias: `CREATE TYPE [s].[n] FROM <base> [NOT NULL];`;
    table: `CREATE TYPE [s].[n] AS TABLE (…)` reusing `_col_type_fragment`.
  - `_drop_type` → `DROP TYPE [s].[n];`.
- Ordering in `emit_sql`: **type drops after object drops** (dependent routines must
  drop first); **type creates before object creates** (routines may reference new
  types).
- Wire types into `build_changes` (`pipeline.py:15`); refactor `cli.diff` to call
  `build_changes` instead of duplicating the diff logic.

## Implementation Constraints

- `TypeReplaced` here is DROP+CREATE only. The dependent-routine 5-step swap is a
  **separate** task (`Task4_ph4_diff_type_swap`); do not implement the swap here, but
  leave `build_changes` structured so the swap task can intercept `TypeReplaced`.
- Reuse `_col_type_fragment`; do not reimplement column rendering.
- Follow `.claude/rules/workflow.md`.

---

## Steps
- [ ] Implement `type_diff.py` dataclasses + `diff_types`.
- [ ] Add `_create_type` / `_drop_type` and ordering into `emit_sql`.
- [ ] Wire types into `build_changes`.
- [ ] Refactor `cli.diff` to call `build_changes` (delete the duplicated logic).
- [ ] Write `tests/diff/test_type_diff.py`; extend `test_pipeline.py` for types.
- [ ] Run `uv run pytest tests/diff` green, then full suite.

## Expected Tests
- alias type added / dropped / replaced
- table type added / dropped / replaced (column-list comparison)
- emit ordering: type drops after object drops, type creates before object creates
- `build_changes` includes type changes; `cli.diff` output matches `build_changes`

## Suggested Commit
```bash
git commit -m "feat(diff): diff TVP/alias types with CREATE/DROP TYPE and wire into build_changes"
```
