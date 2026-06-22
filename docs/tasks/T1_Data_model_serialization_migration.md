# Task T1 — Data model + serialization migration

## Objective

Introduce the `ViewColumn` dataclass and change `ViewDescription.columns` from
`list[str]` to `list[ViewColumn]` (spec §4). Migrate the serializer
(`write_view` → `[[view.columns]]` array-of-tables, §7), the reader
(`read_view`: new array-of-tables shape **and** legacy `list[str]` back-compat,
§7), bump `tool.schema_version` (§7), and migrate the two string-consumers so the
**full existing test suite stays green**. At this stage provenance is name-only
(no resolver yet — that is T2). This task is the breaking type change; every
consumer that touches `view.columns` must be migrated within it.

---

## Target Files

### Create
- (none)

### Modify
- `src/tsql_util/schema/view.py` — add `ViewColumn`; change `ViewDescription.columns` type.
- `src/tsql_util/schema/__init__.py` — export `ViewColumn` (import + `__all__`).
- `src/tsql_util/describe/writer.py` — `write_view` emits `[[view.columns]]`.
- `src/tsql_util/describe/reader.py` — `read_view` parses new shape + legacy `list[str]`.
- `src/tsql_util/schema/meta.py` — bump `SCHEMA_VERSION` `1` → `2`.
- `src/tsql_util/parse/meta_parser.py` — bump its `SCHEMA_VERSION` `1` → `2` (this is the one `build_meta` writes; keep both in sync).
- `src/tsql_util/parse/view_parser.py` — `parse_view_text` must build `list[ViewColumn]` (wrap the existing extracted names as `ViewColumn(name=...)`; keep `ipc.*` / `*` literals as `ViewColumn(name="ipc.*")` so T2's resolver can still expand them).
- `src/tsql_util/parse/orchestrator.py` — `_expand_view_stars` currently iterates `obj.columns` as strings; it must keep working against the new `list[ViewColumn]` (operate on `c.name`, rebuild `ViewColumn` entries). DO NOT delete it (T3 deletes it); just keep it green.
- `src/tsql_util/prisma/mapper.py:303` — `for col_name in view.columns` → `for col in view.columns:` then use `col.name`.
- `src/tsql_util/generate/context.py:67` — `"columns": list(v.columns)` → list of dicts with `name` + `source_*` keys.

### Tests to update
- `tests/describe/test_writer.py` — view column assertions for the array-of-tables shape.
- `tests/describe/test_round_trip.py` — round-trip the new shape AND a legacy `list[str]` fixture.
- `tests/prisma/test_mapper.py` (and any other `tests/prisma/*` touching view columns).
- `tests/generate/test_context.py` — new view-column dict shape.
- Any other test constructing `ViewDescription(columns=[...])` with bare strings — update to `ViewColumn(...)`.

---

## Required Public APIs

```python
@dataclass
class ViewColumn:
    name: str
    source_schema: str = ""
    source_object: str = ""
    source_column: str = ""
    source_kind: str = ""  # "table" | "view" | "synonym" | ""

@dataclass
class ViewDescription:
    schema: str
    name: str
    body: str
    columns: list[ViewColumn] = field(default_factory=list)
    dependencies_references: list[str] = field(default_factory=list)
```

---

## Required Behaviors

- `write_view`: emit `columns` as a tomlkit array-of-tables (`aot()`); each entry
  has `name` ALWAYS; `source_schema`/`source_object`/`source_column`/`source_kind`
  emitted **only when non-empty** (computed columns stay a single `name=` line so
  diffs stay quiet, §7). Only emit the `columns` key at all when `v.columns` is
  non-empty (preserve current behaviour of omitting empty column lists).
- `read_view`: parse the array-of-tables into `ViewColumn(...)`. **Back-compat:** a
  legacy `columns = ["a", "b"]` (list of strings) is wrapped as `ViewColumn(name=s)`;
  a legacy `"a.*"` keeps `name="a.*"`, empty provenance. Detect shape by element
  type (str vs dict/table).
- `SCHEMA_VERSION` bumped to `2` in BOTH `schema/meta.py` and `parse/meta_parser.py`.
  The reader continues to accept whatever integer is present (no version gate on read).
- `prisma/mapper.py` `_view_to_model`: iterate `ViewColumn`s, use `col.name` for the
  Prisma field identifier (behaviour identical to before for name-only columns).
- `generate/context.py` `_view_dict`: `"columns"` becomes a list of dicts —
  `{"name": c.name, "source_schema": c.source_schema, ...}` (include all five keys;
  templates that treated columns as strings are a documented break, §8).

---

## Implementation Constraints

- Use `tomlkit.aot()` / `table()` exactly like `write_table`'s `_column_table` does.
- Do NOT add a resolver here — provenance is name-only. `_expand_view_stars` stays
  (T3 replaces it); just adapt it to the new list element type.
- Keep `from __future__ import annotations` conventions consistent with each file.
- Follow `.claude/rules/workflow.md`: read all target + test files first (use
  `codegraph`), write complete solutions, run tests once, fix once if needed.

---

## Steps
- [ ] Add `ViewColumn`, retype `ViewDescription.columns`, export from `schema/__init__.py`.
- [ ] Update `view_parser.parse_view_text` to emit `list[ViewColumn]`.
- [ ] Adapt `orchestrator._expand_view_stars` to the new element type (keep green).
- [ ] Rewrite `write_view` columns emission (array-of-tables, conditional source_*).
- [ ] Rewrite `read_view` column parsing (new shape + legacy list[str]).
- [ ] Bump both `SCHEMA_VERSION` constants to 2.
- [ ] Migrate `prisma/mapper.py` and `generate/context.py` consumers.
- [ ] Update all affected tests; add a legacy-`list[str]` round-trip test.
- [ ] Run `uv run pytest` — FULL suite green @ ≥80% cov.

## Expected Tests
- writer emits `[[view.columns]]` with `name` + `source_*` (source omitted when empty)
- round-trip new shape → identical `ViewColumn`s
- round-trip legacy `columns = ["a","b"]` → `[ViewColumn(name="a"), ViewColumn(name="b")]`
- prisma mapper builds fields from `ViewColumn.name`
- context `_view_dict` produces list-of-dicts with five keys

## Suggested Commit
```bash
git commit -m "Add ViewColumn provenance model and migrate serialization + consumers"
```
