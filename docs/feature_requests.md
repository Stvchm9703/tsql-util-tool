# Feature Requests — 2026-05-05

Filed against branch `feat/p1-parse-description`. These are deferred enhancements, not bugs (see `bug_founds.md` for bugs).

## FR-1 — Pretty-format `body` text in `parse` output

### Motivation
Today the `parse` command pipes view / procedure / function bodies through `sqlglot.transpile(read="tsql", write="tsql", pretty=True)` for a best-effort pretty-print, then falls back to `sql.strip()` on any sqlglot exception. With the parser-hardening work in Bug 6, most procedure / function / view bodies *do* survive parsing, but the formatted output is uneven:
- Mixed tab/space indentation from the source files leaks straight through.
- When the transpile path fails, the body is left as the raw author text (often hand-edited tabs of width 4 or 6, with trailing whitespace).
- The TOML body field is then noisy under diff and harder to consume from Jinja2 templates.

### Requested behavior
1. **Indent normalization**: convert leading tabs → 4 spaces, strip trailing whitespace, normalize line endings to `\n`. Apply unconditionally — even on the transpile-failure fallback path.
2. **Syntax-recovery formatting**: on transpile failure, attempt secondary heuristics before giving up:
   - Heuristic A: split the body on T-SQL statement separators (`;`, `GO`, `BEGIN`/`END` pairs) and pretty-print each piece independently. If any piece round-trips through sqlglot, splice the pretty output back into the original. The pieces that don't round-trip remain raw but are still re-indented in step 1.
   - Heuristic B: re-indent `BEGIN`/`END` and `IF`/`ELSE` blocks structurally based on token counts even when sqlglot can't build an AST.
3. Make the new behavior opt-out (`--no-pretty-body` flag) so users with strict round-trip needs can keep raw text.

### Acceptance criteria
- All bodies in `samples/ddl_clone_0504/` round-trip with consistent 4-space indentation.
- For the 5 procedures whose body sqlglot still can't transpile (cursors + dynamic SQL), the body is at minimum tab-normalized and trailing-whitespace-clean.
- Unit tests cover (a) the transpile-success path, (b) the transpile-failure path, (c) the `--no-pretty-body` flag.

### Files likely touched
- `src/tsql_util/parse/procedure_parser.py` — `_format_body`
- `src/tsql_util/parse/function_parser.py` — `_format_body`
- `src/tsql_util/parse/view_parser.py` — `_format_body`
- New module: `src/tsql_util/parse/body_format.py` — shared normalizer
- `src/tsql_util/cli.py` — wire the flag

---

## FR-2 — Extract column list for views

### Motivation
P4 (`generate`) renders Jinja2 DAO / docs templates over each described object. Today `ViewDescription.columns` is populated only when sqlglot successfully parses the view's `SELECT` AST and the column set is composed of `exp.Alias` / `exp.Column` / `exp.Star` nodes. On the legacy corpus, most views fall through to the regex-only fallback (Bug 6 fix), so `columns = []`. That blocks DBO generation: a Jinja template that iterates `view.columns` produces an empty class.

### Requested behavior
Add a best-effort column extractor that runs whenever the AST path yields no columns. The extractor should:

1. **Strip the CREATE VIEW header** down to just the inner `SELECT … [FROM …]` text.
2. **Tokenize the top-level select list** — split on `,` while respecting parentheses and string literals (don't split inside `ISNULL(a, b)` or `'foo, bar'`).
3. **Resolve each item to a column name** using these rules in order:
   - `... AS [alias]` or `... AS alias` → `alias` (strip brackets).
   - `[alias] = expression` → `alias` (T-SQL alias-equals form).
   - Bare `[schema.]?[table.]?[col]` (no parens, no operators) → final identifier.
   - Anything else (computed expression with no alias) → skip and emit a structured warning that this view has unnamed columns. Generators can choose to error or render `col_N` placeholders.
4. **Resolve `*` and `tbl.*`** by following the FROM clause when possible. If the FROM target is a table in the same description set, expand to that table's columns. Otherwise leave `*` in the column list and let downstream tools decide.

### Acceptance criteria
- For `samples/ddl_clone_0504/vw_*.sql`, `view.columns` is populated for ≥90% of views (the remaining views likely have CTE-driven column lists outside scope).
- The DAO generator emits one `@dataclass` field per column for every view in the corpus.
- Existing AST-based extraction stays as the primary path; regex extractor only runs when AST yields `[]`.
- Unit tests cover: (a) plain `col, col, col`, (b) `expr AS alias`, (c) `alias = expr`, (d) `tbl.*` expansion against another table description, (e) computed expression with no alias.

### Files likely touched
- `src/tsql_util/parse/view_parser.py` — add `_extract_columns_from_select_text`
- New module (optional): `src/tsql_util/parse/select_columns.py` — tokenizer + resolver
- `tests/parse/test_view_parser.py` — new test cases

---

## Notes on prioritization
- FR-2 unblocks P4 DBO generation against legacy bodies, so it should land before any team-facing `generate` rollout.
- FR-1 is quality-of-life and can ship after FR-2.
