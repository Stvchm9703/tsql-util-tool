# Task T3 — Pipeline wiring + integration

## Objective

Wire the T2 resolver into both pipelines (spec §6), delete the obsolete naive
post-pass, verify the diff layer does not compare view columns as strings (§8), and
add an integration fixture proving end-to-end expansion + provenance. **Depends on
T2.**

---

## Target Files

### Modify
- `src/tsql_util/parse/orchestrator.py` — at line ~85 (`_expand_view_stars(objects)`)
  call `expand_views(objects)` instead; **DELETE** the now-obsolete
  `_expand_view_stars` function (§6). Add the import from
  `tsql_util.parse.view_columns`.
- `src/tsql_util/cli.py` `backup` command — after extraction and BEFORE `_run_writes`,
  INSIDE the `with connector.connect() as conn:` block, call
  `expand_views([*tables, *views, *procs?..., *synonyms, *alias_types])`. Per §6 the
  catalog needs tables + views + synonyms at minimum; pass the full object set that
  exists at that point (`tables`, `views`, `synonyms`, `alias_types` — include
  `procs`/`funcs`/`indexes` only if harmless; they are ignored by the catalog).
  Import `expand_views`.
- (verify only) `src/tsql_util/diff/loader.py` + `src/tsql_util/diff/object_diff.py`
  — confirm views are diffed by BODY, not by comparing `columns` as raw strings (§8).
  `object_diff.diff_objects` already normalizes `obj.body` only — confirm no
  column-string comparison sneaks in; adjust ONLY if a real string comparison exists.

### Tests
- `tests/integration/test_snapshot_parse.py` — add a fixture: a small DDL set
  (a table + a view selecting `ipc.*` from it via an aliased FROM) parsed end-to-end,
  asserting the written/loaded view has expanded columns WITH provenance
  (`source_schema`/`source_object`/`source_column`/`source_kind="table"`).

---

## Required Behaviors

- `orchestrator.parse_directory` calls `expand_views(objects)` where it currently
  calls `_expand_view_stars(objects)`; `_expand_view_stars` is removed entirely and
  has no remaining callers.
- `cli.backup` runs the same `expand_views(...)` post-pass over the extracted objects
  inside the connection block, before any `write_view` happens, so backed-up views
  carry resolved provenance (no `sys.columns` / DMV query — provenance comes from the
  AST + catalog, §6).
- Diff behaviour for views is unchanged (drop/create by body; columns informational,
  §8). No column-level `ALTER`s for views.
- Integration fixture demonstrates `ipc.*` expansion + provenance through the real
  parse → write → read path.

---

## Implementation Constraints

- `expand_views` mutates in place and returns `None` — call it for its side effect.
- Do NOT re-implement resolution logic here; only wire the T2 function.
- Keep the `cli.backup` change minimal and inside the existing `with` block; do not
  reorder extraction or writes otherwise.
- If `diff` genuinely compares columns as strings, the minimal fix is to drop that
  comparison (views diff by body) — but FIRST confirm it actually does; current code
  does not, so likely a no-op beyond a confirming test/comment.
- Follow `.claude/rules/workflow.md` (read first via `codegraph`, complete solution,
  run scoped tests once).

## Steps
- [ ] Swap the orchestrator post-pass to `expand_views`; delete `_expand_view_stars`.
- [ ] Wire `expand_views(...)` into `cli.backup` before `_run_writes`.
- [ ] Verify `diff/loader.py` + `diff/object_diff.py` (no view-column string compare).
- [ ] Add the integration fixture to `tests/integration/test_snapshot_parse.py`.
- [ ] Run `uv run pytest` + `uv run pytest -m integration --no-cov` green.

## Expected Tests
- integration: table + `ipc.*` view → expanded columns with table provenance
- orchestrator path still green; no reference to deleted `_expand_view_stars`

## Suggested Commit
```bash
git commit -m "Wire AST view-column resolver into parse and backup pipelines"
```
