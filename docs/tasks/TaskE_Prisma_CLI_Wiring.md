# Task E — Prisma package exports + `parse --prisma` CLI wiring

## Objective

Expose `build_prisma_schema` and `emit_prisma` from the package, and add an opt-in
`--prisma PATH` option to the `parse` command that groups `ParseResult.objects` and
writes the generated schema file. Default off; existing behavior unchanged. Spec §3
(__init__), §4 (CLI flow), §5.

---

## Target Files

### Create / Modify

- src/tsql_util/prisma/__init__.py  (exports `build_prisma_schema`, `emit_prisma`)
- src/tsql_util/cli.py              (add `--prisma` option + flow to `parse`)
- tests/cli/test_parse_command.py   (add a CLI test)

### Depends on

- Task C (mapper) and Task D (emitter) complete and passing.

---

## __init__.py

```python
from tsql_util.prisma.mapper import build_prisma_schema
from tsql_util.prisma.emitter import emit_prisma

__all__ = ["build_prisma_schema", "emit_prisma"]
```

---

## CLI flow (§4) — add to the existing `parse` command in src/tsql_util/cli.py

Add a new option mirroring existing style (e.g. `typer.Option(None, "--prisma")`):

```python
prisma: Path | None = typer.Option(
    None, "--prisma", help="Also generate a Prisma schema file at PATH (default: off)."
),
```

After `parse_directory(...)` returns and the existing echo/skipped block runs:

1. If `prisma is None` -> do nothing (current behavior).
2. Group `result.objects` by dataclass type:
   - tables  = [o for o in result.objects if isinstance(o, TableDescription)]
   - views   = [o for o in result.objects if isinstance(o, ViewDescription)]
   - ttypes  = [o for o in result.objects if isinstance(o, TableTypeDescription)]
   - indexes = [o for o in result.objects if isinstance(o, IndexDescription)]
   (AliasTypeDescription, procedures, functions, synonyms are ignored.)
3. `schema = build_prisma_schema(tables, views, ttypes, indexes)`
   `text = emit_prisma(schema)`
4. `prisma.parent.mkdir(parents=True, exist_ok=True)`; `prisma.write_text(text, encoding="utf-8")`
5. `typer.echo(f"wrote prisma schema to {prisma}")`

Import the description dataclasses from `tsql_util.schema` and the prisma helpers from
`tsql_util.prisma`. Do not change TOML output or any other command.

---

## Implementation Constraints

- Mirror existing option style in cli.py (e.g. `-o`/`--output` uses
  `typer.Option(..., "-o", "--output")`; this one is opt-in so default `None`).
- Keep imports at module top with the other imports.
- No behavior change when `--prisma` is omitted.

---

## Steps

- [ ] Create `src/tsql_util/prisma/__init__.py` with exports.
- [ ] Add `--prisma` option + flow to `parse` in `cli.py`.
- [ ] Add CLI test to `tests/cli/test_parse_command.py`.
- [ ] Run `uv run pytest -q tests/cli/test_parse_command.py`.
- [ ] Mark TaskE complete in TASKS.md.

---

## Expected Tests (§12)

- `parse <fixtures> -o <out> --prisma <out.prisma>` exits 0 and writes the file.
- File contains: `datasource db {`, `provider = "sqlserver"`, a known model
  (e.g. `model Users {` from the Users fixture), and `@@schema("dbo")`.
- Existing parse tests still pass (no behavior change without the flag) — runs in suite.
- No DB connection needed (uses tests/fixtures/ddl).

---

## Suggested Commit

```bash
git commit -m "feat(prisma): export package + wire parse --prisma flag (cli.py)"
```
