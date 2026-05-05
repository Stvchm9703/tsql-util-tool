# Bug Findings — 2026-05-05

Review against `samples/ddl_clone_0504/` (133 .sql files). Branch: `feat/p1-parse-description`.

## Test baseline
- Unit tests: 132 passed, 84% coverage.
- Integration tests: 4 passed, 4 failed due to missing system lib `libodbc.2.dylib` (env, not code).

## Bug 1 — `generate` per-object detection breaks on whitespace
**File**: `src/tsql_util/generate/renderer.py:146`

```python
if f"{{{{{singular}.name}}}}" in out_rel or f"{{{{{singular}.name}}}}" in rel_str:
```

This builds the literal `{{table.name}}` (no spaces). But the templates shipped by `init-template` and under `docs/templates/python_dataclass/` are named `{{ table.name }}.py.j2` (with spaces). The check never matches → falls into the non-per-object branch → template renders without a `table` binding → `UndefinedError: 'table' is undefined`.

**Fix**: detect with a whitespace-tolerant regex; use the same regex for path substitution at line 153.

**Repro**:
```
uv run tsql-util parse samples/ddl_clone_0504 -o /tmp/desc
uv run tsql-util init-template -o /tmp/tpl
uv run tsql-util generate /tmp/desc --template /tmp/tpl -o /tmp/gen   # crashes
```

## Bug 2 — `markdown_schema` template assumes `default` always present
**Files**: `src/tsql_util/generate/context.py:17`, `docs/templates/markdown_schema/tables.md.j2:7`

`_column_dict` only sets `d["default"]` when not None, but the renderer uses `StrictUndefined`. Template line `{{ c.default if c.default else "" }}` raises `UndefinedError: 'dict object' has no attribute 'default'` for any column without a default.

**Fix**: emit `default: None` unconditionally in `_column_dict` (safer for user-written templates than patching the template).

## Bug 3 — `diff` silently drops table-level add/drop
**File**: `src/tsql_util/cli.py:55-58`

```python
elif qn not in ds_a.tables:
    pass  # table added — not emitted as ALTER TABLE yet
else:
    pass  # table dropped — not emitted yet
```

A whole-table CREATE/DROP is silently skipped — users see only column-level diffs. No `TableAdded`/`TableDropped` change classes exist.

**Fix**: introduce `TableAdded` / `TableDropped` records, emit `CREATE TABLE` / `DROP TABLE` SQL in `sql_emitter.emit_sql`, and route them from the CLI loop.

## Bug 4 — Inline `PRIMARY KEY` doesn't drive `nullable=false`
**File**: `src/tsql_util/parse/table_parser.py`

For `samples/ddl_clone_0504/Customer.sql`:

```sql
Id  int identity  constraint PK_Customer  primary key,
```

parses to `nullable = true` in `dbo.Customer.toml`, even though PK columns are inherently NOT NULL.

**Fix**: after constraint extraction, force `nullable=False` for any column that participates in a PRIMARY KEY constraint.

## Bug 5 — Length-less `char` parsed without size
**File**: `src/tsql_util/parse/table_parser.py`

`RecordStatus char` (no `(n)`) parses to `data_type = "CHAR"`, but T-SQL defaults the length to 1 → ambiguous downstream. Same for `nchar`, `binary`, `varchar`, `nvarchar` when length is omitted (T-SQL default is 1 for `char`/`nchar`/`binary`; `varchar`/`nvarchar` length 1 in column context).

**Fix**: when sqlglot reports these types without an explicit length, normalize to `CHAR(1)` etc.

## Bug 6 — Procedure / function / view parsers bail when sqlglot raises
**Files**: `src/tsql_util/parse/procedure_parser.py`, `src/tsql_util/parse/function_parser.py`, `src/tsql_util/parse/view_parser.py`

Body-preserving parsers called `parse_statements(sql)` *outside* a try/except. sqlglot's tsql parser frequently raises `ParseError` on real-world bodies (cursors, nested `BEGIN TRY/CATCH`, dynamic SQL, OUTPUT clauses, complex SELECT in views). The exception propagated, the orchestrator caught it as `_Skipped`, and the whole object was lost — even though the body is preserved as raw text and name+params can be extracted by regex.

Symptoms on `samples/ddl_clone_0504/`:
- procedures parsed: 4 of 22 unique (~82% drop)
- functions parsed: 4 of 5
- views parsed: 19 of 20 (`vw_ReceiptInfo` skipped)

**Fix**:
1. Wrap `parse_statements` in `try/except` inside each body-preserving parser; on failure, fall through to regex-based name + parameter extraction. Body is preserved by the existing `_format_body` (which already handles transpile failure).
2. Make the regex name extractor schema-prefix-optional (was forcing `schema.name`, broke unqualified procs like `Usp_GetProductApplicableDiscounts`).

After fix on the same corpus:
- procedures: 22 of 22 unique (one `.sql` file is a `_oldbk_0416` backup of the same proc — last write wins)
- functions: 5 of 5
- views: 20 of 20

## Note — sqlglot WARNING noise still on stderr
sqlglot emits WARNINGs for every fallback to its `Command` node. With Bug 6 fixed, those WARNINGs are no longer hiding real failures — but they remain noisy on stderr. Not silenced here on purpose: future regressions in the body-preserving parsers will surface as `procedure parse error: …` lines from the orchestrator's skipped list, which is the right channel.
~10 of ~14 `usp_*` files in `samples/ddl_clone_0504/` fail procedure parsing through sqlglot (e.g., `usp_CheckOutSale`, `usp_CreateSingleDraftSale`, `usp_DeleteAndSaveDiscountResultForSalesRecord`). Tracked under `docs/plans/P1.5-parser-hardening.md`; not addressed in this debug pass.
