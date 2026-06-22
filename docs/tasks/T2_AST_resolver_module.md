# Task T2 — AST resolver module

## Objective

Implement the shared AST-based view-column resolver (spec §5) in a NEW module
`src/tsql_util/parse/view_columns.py`: `build_catalog`, `resolve_view_columns`,
`expand_views`. It maps `FROM`/`JOIN` aliases to real source objects (tables,
views, synonyms), follows synonyms to their base (warn when unreachable), expands
view-of-view in dependency order, and emits per-column structured provenance
(`ViewColumn`, added in T1). Never crash: wrap resolution in try/except and fall
back to name-only columns (§9). This task is **new files only** plus the
`ViewColumn` type already added in T1 — the most isolated unit.

**Depends on T1** (imports `ViewColumn`). Do not start until T1 is green.

---

## Target Files

### Create
- `src/tsql_util/parse/view_columns.py`
- `tests/parse/test_view_columns.py`

### Modify
- (none — `ViewColumn` export and `parse_view_text` literal emission come from T1)

---

## Required Public APIs

```python
def build_catalog(objects: list[Any]) -> Catalog: ...
def resolve_view_columns(view: ViewDescription, catalog: Catalog) -> list[ViewColumn]: ...
def expand_views(objects: list[Any]) -> None: ...
```

`Catalog` is an internal type you define (index objects by `(schema, name)` AND by
bare lowercased `name`; record kind ∈ {table, view, synonym} + the object's
columns). View columns may be unresolved initially and are filled in topo order.

---

## Required Behaviors (spec §4, §5, §9)

1. **Catalog** — index tables/views/synonyms by `(schema.lower(), name.lower())` and
   by bare `name.lower()`. Record kind + columns. Bare-name lookup used only when
   unambiguous; prefer exact `(schema, name)` from the alias's qualified name (§9
   cross-schema collision).
2. **Alias map** from the AST `FROM`/`JOIN` (reuse `parse_statements` /
   `sqlglot_facade`): handle `FROM dbo.T AS a`, `FROM dbo.T a`, `FROM T` (alias =
   name). Derived tables / TVF / `APPLY` / `OPENJSON` / `PIVOT` → that alias is
   unresolved.
3. **Source resolution** — direct table/view; **synonym → follow**
   `target_schema`/`target_name` to base, recording the *base* object and the *base*
   `source_kind` (`"table"`/`"view"`). Synonym whose base is NOT in the catalog →
   `source_kind="synonym"`, `source_*` records the synonym itself, **emit a warning**
   (use `warnings.warn` or the project's logging — match sibling parser style).
4. **Walk `select.expressions` in order**, emit `ViewColumn`s per §4:
   - `alias.*` → one `ViewColumn` per source column, fully populated (`name` = source
     column name, `source_*` = resolved object, `source_kind` = resolved base kind).
   - `alias.Col [AS X]` → `name = X or Col`, `source_*` from alias. If alias is an
     un-back-traceable synonym: `source_*` = synonym, `source_kind="synonym"`.
   - computed / expression / function / unknown alias → `name` set, `source_*` empty,
     `source_kind=""`.
   - bare `*` → expand ONLY when exactly one resolvable source and NO joins; otherwise
     a single sentinel `ViewColumn(name="*")` (§4, §9 — `SELECT *` over a join is a
     documented limitation).
   - `syn.*` where `syn` is an un-back-traceable synonym → single sentinel
     `ViewColumn(name="*")` (or keep the `syn.*` literal) and warn.
5. **`resolve_view_columns` fallback** — on sqlglot parse failure OR any exception,
   fall back to the existing best-effort name extractor (`extract_view_columns` from
   `parse.select_columns`) wrapped as name-only `ViewColumn`s, empty provenance (§9).
6. **`expand_views`** — topologically order views via
   `dependency.build_dependency_graph` + `topological_order` (suppress
   `DependencyCycleError` / any exception, leaving cyclic views best-effort, §9).
   Resolve each view in order and feed the resolved view's columns back into the
   catalog so a later `thatview.*` expands. Mutates `view.columns` in place.
7. Identifiers compared case-insensitively (lowercased keys, §9), matching SQL Server.

---

## Implementation Constraints

- Reuse `parse_statements` from `tsql_util.parse.sqlglot_facade`; use
  `sqlglot.expressions` (`exp.Select`, `exp.From`, `exp.Join`, `exp.Table`,
  `exp.Alias`, `exp.Column`, `exp.Star`) for the alias map and select walk.
- Reuse `build_dependency_graph` + `topological_order` from `parse.dependency` (the
  graph nodes carry `obj=` on the node data; map qualified names back to objects).
- Reuse `extract_view_columns` from `parse.select_columns` for the fallback path.
- NEVER crash — top-level try/except per §9; mirror the body-preserving parser style
  (`parse_view_text` uses `except Exception: ... fallback`).
- Do NOT modify the orchestrator or cli wiring here — that is T3.
- Follow `.claude/rules/workflow.md` (read first via `codegraph`, complete solution,
  run scoped tests once).

---

## Steps
- [ ] Implement `Catalog` + `build_catalog`.
- [ ] Implement alias-map extraction from the AST.
- [ ] Implement source resolution incl. synonym follow + warn.
- [ ] Implement the select-expression walk emitting `ViewColumn`s per §4.
- [ ] Implement `resolve_view_columns` with try/except → name-only fallback.
- [ ] Implement `expand_views` (topo order, cycle-safe, feed-back).
- [ ] Write `tests/parse/test_view_columns.py` covering every §10 case.
- [ ] Run `uv run pytest tests/parse/test_view_columns.py` green, then full suite.

## Expected Tests (spec §10)
- alias `AS`, alias bare, no-alias, schema-qualified
- `ipc.*` → table columns (provenance populated)
- `v.*` → view columns via topo order
- synonym → base table (transparent, base kind)
- synonym → unreachable base (warn + name-only / `source_kind="synonym"`)
- bare `*` single source (expand) vs bare `*` over join (sentinel)
- computed column (empty provenance)
- unparseable body (fallback to name-only)
- cross-schema same-name collision (prefer exact (schema,name))

## Suggested Commit
```bash
git commit -m "Add AST view-column resolver with structured provenance"
```
