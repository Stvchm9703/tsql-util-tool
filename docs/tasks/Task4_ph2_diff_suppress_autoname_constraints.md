# Task 4.ph2 — Diff: suppress auto-hash-named constraint diffs

## Objective

One-sided constraints with SQL Server auto-generated hash names
(`FK__ReceiptRe__Print__53AD53A4`, `PK__CashAdju__3214EC0712EA803B`) fill the
migration with DROP/ADD noise (`samples_diff/mig__260630_1808.sql:52-72`). Per the
user's decision, suppress diffs for one-sided constraints whose names match the
auto-name pattern. Plan section 2.

**No code dependencies.** Runs in parallel with `Task4_ph2_diff_alter_view_and_go`.
Phase 2.

---

## Target Files

### Modify
- `src/tsql_util/diff/table_diff.py` (`diff_tables` at line 95; `_structural_key`
  at line 69; `ConstraintAdded`/`ConstraintDropped` at lines 32/38)

### Modify (tests)
- `tests/diff/test_table_diff.py`

---

## Required Behaviors

- Add `_AUTO_NAME_RE = re.compile(r"^(PK|FK|UQ|DF|CK)__.+__[0-9A-Fa-f]{8}$")`.
- In `diff_tables`, when a constraint exists on only one side **and** its name
  matches `_AUTO_NAME_RE`, emit **no** `ConstraintDropped`/`ConstraintAdded`.
- Structurally-equal pairs with differing hash names are already suppressed by
  `_structural_key` — do not regress that path; only the one-sided case changes.

## Implementation Constraints

- Change only the one-sided constraint emission in `diff_tables`; leave column and
  structural-key logic untouched.
- Follow `.claude/rules/workflow.md`.

---

## Steps
- [ ] Add `_AUTO_NAME_RE` and the one-sided suppression guard in `diff_tables`.
- [ ] Add tests: auto-named one-sided constraint → no change; explicitly-named
      one-sided constraint → still emitted.
- [ ] Run `uv run pytest tests/diff/test_table_diff.py` green, then full suite.

## Expected Tests
- `test_autoname_constraint_only_on_source_suppressed`
- `test_autoname_constraint_only_on_target_suppressed`
- `test_explicit_named_one_sided_constraint_still_emitted`

## Suggested Commit
```bash
git commit -m "fix(diff): suppress one-sided auto-hash-named constraint diffs"
```
