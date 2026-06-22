# View Column Resolution & Provenance — Design

- **Date:** 2026-06-22
- **Status:** Approved (design); implementation pending
- **Area:** `parse/`, `backup/`, `describe/`, `schema/`, plus `prisma/`, `generate/`, `diff/` consumers

## 1. Goal

Turn a view's `SELECT` list — including `ipc.*` wildcards and bare `SELECT *` —
into an explicit, ordered list of columns where **each column records its output
name plus structured provenance** (which source schema / object / column / kind it
came from).

Resolution uses the parsed **AST** to map `FROM` / `JOIN` aliases to their real
source objects (tables, views, synonyms), follows synonyms to their base object,
and expands view-of-view in dependency order. The same behavior runs in both the
`parse` (offline) and `backup` (live DB) commands.

### Worked example

```sql
CREATE VIEW dbo.IpcSummary AS
SELECT ipc.*, ord.Status AS OrderStatus, a.Qty + a.Spare AS TotalQty
FROM   dbo.IpcDetail AS ipc
JOIN   dbo.OrderHeader ord ON ord.Id = ipc.OrderId
JOIN   dbo.Allocation  a   ON a.IpcId = ipc.Id;
```

Given `dbo.IpcDetail(Id, OrderId, PartNo)`, the reformed column list becomes:

| name        | source_schema | source_object | source_column | source_kind |
| ----------- | ------------- | ------------- | ------------- | ----------- |
| Id          | dbo           | IpcDetail     | Id            | table       |
| OrderId     | dbo           | IpcDetail     | OrderId       | table       |
| PartNo      | dbo           | IpcDetail     | PartNo        | table       |
| OrderStatus | dbo           | OrderHeader   | Status        | table       |
| TotalQty    |               |               |               |             |

`TotalQty` is a computed expression, so its provenance is left empty.

## 2. Background — what already exists

The "expand `ipc.*`" idea is **partially built but incomplete**:

- **Column capture** — `view_parser._extract_select_columns` and the regex
  fallback in `select_columns.py` already preserve `ipc.*` as the literal string
  `"ipc.*"` (and bare `*` as `"*"`) in `ViewDescription.columns`, explicitly so a
  later pass can expand them.
- **The expansion pass** — `orchestrator._expand_view_stars` (`orchestrator.py:184`)
  loops views and tries to expand `tbl.*` → table columns, but is **naive**: it
  looks the prefix up *as if it were a literal table name*
  (`tables_by_name.get("ipc")`). It never reads `FROM ... AS ipc`, so a real alias
  fails to resolve. It also ignores schema, only consults tables (not views /
  synonyms), and never expands a bare `*`.
- **The `backup` path** — `ddl_extractor.extract_views` does not populate `columns`
  at all; view columns are empty after a backup.

This design supplies the **missing alias-resolution layer** the post-pass always
needed, adds provenance, and unifies `parse` and `backup`.

## 3. Decisions (locked)

| Decision | Choice |
| -------- | ------ |
| Architecture | **A — one shared AST resolver**, run as a topological post-pass in both pipelines, resolving against the catalog of known objects. |
| Field detail | **Name + structured provenance** (`source_schema` / `source_object` / `source_column` / `source_kind`). No data types (left for a future extension). |
| Resolution targets | **Tables + views + synonyms.** Views expanded in dependency order; synonyms followed to base. |
| Commands | **`parse` and `backup`.** Both call the same post-pass; no DMV / `sys.columns` needed. |
| Synonyms | **Best-effort.** Follow `target_schema`/`target_name` to the base object and expand its fields when reachable; when the base cannot be back-traced (not in the catalog), leave the column unexpanded and **emit a warning**. |

## 4. Data model — `schema/view.py`

New dataclass; `ViewDescription.columns` changes from `list[str]` to
`list[ViewColumn]`:

```python
@dataclass
class ViewColumn:
    name: str               # output column name
    source_schema: str = "" # "dbo"        ("" => computed / unresolved)
    source_object: str = "" # "IpcDetail"
    source_column: str = "" # "OrderId"
    source_kind: str = ""   # "table" | "view" | "synonym" | "" (computed/unknown)
```

`source_kind` values:

- `"table"` / `"view"` — provenance points at a real base object. Synonyms are
  followed **transparently**: when a synonym is back-traced to its base, `source_*`
  records the base object and `source_kind` is the **base** kind (`"table"`/`"view"`).
- `"synonym"` — the nearest resolved source is a synonym we could **not** back-trace
  to its base (base not in the catalog). `source_*` records the synonym itself; the
  base fields are unknown. The resolver also emits a warning.
- `""` — computed / expression / unknown.

Provenance semantics:

- `ipc.*` → one `ViewColumn` per source column, fully populated (`name` = source
  column name, `source_*` = resolved object, `source_kind` = resolved base kind).
- `ipc.OrderId [AS X]` → `name` = `X` or `OrderId`, `source_*` from alias `ipc`.
  If `ipc` is an un-back-traceable synonym, `source_*` = the synonym and
  `source_kind = "synonym"`.
- Computed / expression / unresolvable (`a + b AS Total`, function calls,
  unknown alias) → `name` set, `source_*` empty, `source_kind = ""`.
- Bare `*` → expanded only when exactly one resolvable source in `FROM` (no joins);
  otherwise a single sentinel `ViewColumn(name="*")` (preserves today's
  "leave literal" behavior).
- `syn.*` where `syn` is an un-back-traceable synonym → cannot expand the field
  list, so it stays a single sentinel `ViewColumn(name="*", ...)` and the resolver
  warns (per the §3 synonym decision).

Every view column is a uniform `ViewColumn`; provenance is always best-effort.

## 5. New module — `parse/view_columns.py`

- `build_catalog(objects) -> Catalog` — index tables / views / synonyms by
  `(schema, name)` and by bare `name` (lowercased), recording kind + columns.
  View columns may be unresolved at first and are filled in topo order.
- `resolve_view_columns(view, catalog) -> list[ViewColumn]`:
  1. Parse `view.body` with sqlglot (reuse `parse_statements`). On failure, fall
     back to the existing best-effort name extractor (`extract_view_columns`) with
     empty provenance.
  2. Build an **alias map** from the AST `FROM` / `JOIN`: handle `FROM dbo.T AS a`,
     `FROM dbo.T a`, `FROM T` (alias = name); derived tables / TVF / `APPLY` →
     unresolved.
  3. Resolve each source against the catalog: direct table / view; **synonym →
     follow** `target_schema`/`target_name` to its base; missing → unresolved
     (warn for synonyms whose base cannot be back-traced).
  4. Walk `select.expressions` in order and emit `ViewColumn`s per the semantics in
     §4 (`alias.*` expand, bare `*` expand-or-sentinel, `expr AS x` / `col` name +
     provenance, else name-only).
- `expand_views(objects) -> None` — topologically order views via
  `dependency.build_dependency_graph` + `topological_order` (suppress cycles,
  leaving cyclic views best-effort), resolve each, and feed each resolved view back
  into the catalog so later views can expand `thatview.*`.

This **replaces** `orchestrator._expand_view_stars` (deleted).

## 6. Wiring

- **parse:** `orchestrator.parse_directory` calls `expand_views(objects)` where it
  currently calls `_expand_view_stars` (`orchestrator.py:85`). `parse_view_text`
  keeps emitting literal `ipc.*` so the post-pass resolves against the full set.
- **backup:** `cli.py` `backup` calls the same
  `expand_views([*tables, *views, *synonyms, ...])` after extraction and before
  `_run_writes` (inside the `connector.connect()` block). The view bodies are
  already fetched by `extract_views`; provenance comes from the AST + catalog, so
  no `sys.columns` / DMV query is required.

## 7. Serialization & schema version

- `writer.write_view` emits `columns` as an array-of-tables; `name` always,
  `source_*` only when non-empty (computed columns stay a single `name=` line,
  keeping diffs quiet):

  ```toml
  [[view.columns]]
  name = "OrderId"
  source_schema = "dbo"
  source_object = "IpcDetail"
  source_column = "OrderId"
  source_kind = "table"

  [[view.columns]]
  name = "TotalQty"   # computed — no source
  ```

- `reader.read_view` (`reader.py:113`) parses the array-of-tables into
  `ViewColumn`. **Backward-compat:** a legacy `list[str]` (`columns = ["a", "b"]`)
  is wrapped as `ViewColumn(name=s)`; a legacy `"a.*"` keeps `name="a.*"` with empty
  provenance. This advances the roadmap item "robust description loading".
- Bump `tool.schema_version` in `meta` per the project convention, and update the
  reader to accept both old and new shapes.

## 8. Consumer updates

- `prisma/mapper.py:303` — `for col_name in view.columns` → `for col in
  view.columns: name = col.name`.
- `generate/context.py:67` — `"columns": list(v.columns)` → a list of dicts
  (`name` + `source_*` keys). **Breaking for custom templates** that treat view
  columns as plain strings; call out in the changelog / migration note.
- `diff` — views are drop/create by body, so view columns are informational; do not
  emit column-level `ALTER`s for views. Confirm `diff/loader` + `diff/object_diff`
  do not compare view columns as strings during implementation.

## 9. Edge cases & policy

- Never crash — wrap resolution in `try/except` like the sibling body-preserving
  parsers; on any failure, fall back to name-only columns.
- Unresolvable alias / derived table / TVF / `OPENJSON` / `PIVOT` → name-only,
  empty provenance.
- **Synonym whose base is not in the catalog** → leave the column unexpanded and
  emit a warning (do not fabricate fields).
- Cyclic view dependencies → process outside topo order with whatever catalog is
  available; unresolved `*` stays a sentinel.
- Cross-schema same-name objects → prefer an exact `(schema, name)` match from the
  alias's qualified name; fall back to bare-name only when unambiguous.
- `SELECT *` over a join → sentinel, not expanded (documented limitation — column
  order/origin is ambiguous without a full ordered catalog).
- Identifiers compared case-insensitively (lowercased keys), matching SQL Server.

## 10. Testing

- New `tests/parse/test_view_columns.py`: alias `AS`, alias bare, no-alias,
  schema-qualified, `ipc.*` → table columns, `v.*` → view (topo order),
  synonym → base table, synonym → unreachable base (warn + name-only),
  bare `*` single source, bare `*` over join (sentinel), computed column (empty
  provenance), unparseable body (fallback), cross-schema collision.
- Writer/reader round-trip with the new shape **and** legacy `list[str]`
  back-compat (`tests/describe/test_writer.py`, `tests/describe/test_round_trip.py`).
- Updated `prisma` + `generate` context tests for the new column shape.
- Orchestrator/integration fixture: a small DDL set (table + view using `ipc.*`) →
  expanded columns with provenance (extend
  `tests/integration/test_snapshot_parse.py` or add a fixture).
- Keep the coverage gate (≥ 80%) green.

## 11. Out of scope (YAGNI)

- Pulling **data types** into view columns — the `ViewColumn` shape leaves room for
  a future `data_type` field, but types are not part of this change.
- Approach-B engine-exact resolution in `backup` (`sys.columns` +
  `sys.dm_sql_referenced_entities`) — a possible future enhancement if AST
  resolution proves insufficient for live-DB edge cases.
- Resolving columns through arbitrary CTEs / nested expressions beyond top-level
  `FROM`/`JOIN` alias mapping.

## 12. Build sequence

1. Add `ViewColumn` to `schema/view.py`; change `ViewDescription.columns` type.
2. Implement `parse/view_columns.py` (`build_catalog`, `resolve_view_columns`,
   `expand_views`).
3. Swap the orchestrator post-pass; wire the backup post-pass.
4. Update `writer.write_view` + `reader.read_view` (new shape + legacy compat);
   bump `schema_version`.
5. Update `prisma/mapper.py` and `generate/context.py` consumers; verify `diff`.
6. Tests (unit + writer/reader round-trip + integration); run `ruff`, `ty`,
   `pytest`.
