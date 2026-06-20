# Execution plan: build the `migrate` command group via parallel builder agents

## Context

The feature design is already approved in
`/Users/stephencheng/.claude/plans/validated-sauteeing-teapot.md` (a `migrate`
Typer sub-command group: `init`, `new`, `up`, `down`/`rollback`, `status`, `load`).
This plan turns that design into **isolated, parallelizable builder tasks**, records
them with the task-management skill (`TASKS.md`), and schedules `builder` subagents.

The migrate modules form a dependency DAG, not a flat set — two builders editing
`cli.py`/`pyproject.toml` at once would clobber each other, and the DB layer imports
the pure core. So we extract the maximum *safe* parallelism: **Wave 1 runs two
builders concurrently**, then two dependent waves. Shared **interface contracts**
(below) are fixed up front so each builder codes against a stable surface.

## Task breakdown & dependency DAG

```
Wave 1 (parallel):   T1 pure-core ──┐        T2 diff-pipeline (independent)
                                    │
Wave 2 (after T1):              T3 db-layer
                                    │
Wave 3 (after T1+T2+T3):        T4 cli-integration + tests + docs
```

| Task | Builder owns (create/modify) | Depends on |
|---|---|---|
| **T1 — pure core** | `src/tsql_util/migrate/{__init__,layout,migration,repository,config,initializer}.py`, `src/tsql_util/migrate/_starter/*`, `tests/migrate/{__init__,test_migration,test_repository,test_layout_config}.py` | — |
| **T2 — diff pipeline** | `src/tsql_util/diff/pipeline.py`, `tests/diff/test_pipeline.py` | — (existing diff pkg only) |
| **T3 — DB layer** | `src/tsql_util/migrate/{tracker,runner}.py` | T1 |
| **T4 — CLI + integration** | `src/tsql_util/cli.py` (add group + 7 subcommands + printers), `pyproject.toml` (coverage `omit`), `tests/cli/test_migrate_command.py`, `tests/integration/test_migrate_apply.py`, `README.md`, `.env.example` | T1, T2, T3 |

**File ownership is disjoint within each wave** — T1 and T2 touch no common file, so
they run truly in parallel. T4 is the only task that edits `cli.py`/`pyproject.toml`.

## Shared interface contracts (authoritative — all builders code to these)

**`migrate/layout.py`** — constants `CONFIG_FILENAME="migrate.toml"`,
`MIGRATIONS_DIRNAME="migrations"`, `SCHEMA_FILENAME="schema.sql"`,
`DEFAULT_TRACKING_SCHEMA="dbo"`, `DEFAULT_TRACKING_TABLE="__migrations"`; functions
`config_path(root)`, `migrations_dir(root)`, `schema_path(root)`,
`make_version(now=None)->"%Y%m%d_%H%M%S"`, `slugify(name)->str`,
`make_filename(version,name)->"{version}_{slug}.sql"`,
`parse_filename(filename)->tuple[str,str]|None`.

**`migrate/migration.py`** — markers `-- migrate:up` / `-- migrate:down`
(case-insensitive, flexible whitespace);
`@dataclass(frozen=True) Migration(version:str, name:str, path:Path, up_sql:str,
down_sql:str)` with `@property checksum->str`; `checksum_of(sql)->sha256 hex`;
`split_sections(text)->tuple[up,down]`; `parse_migration_file(path)->Migration`;
`render_blank(name)->str`; `render_with_up(name, up_sql)->str`.

**`migrate/repository.py`** —
`@dataclass(frozen=True) AppliedRow(version, name, applied_at, checksum)`;
`@dataclass StatusRow(version, name, state, applied_at="")` with
`state ∈ {applied,pending,drifted,missing}`;
`discover_migrations(migrations_dir)->list[Migration]` (sorted by version, skip
non-matching names); `compute_status(migrations, applied:dict[str,AppliedRow])
->list[StatusRow]`; `pending(migrations, applied)->list[Migration]`;
`has_pending_or_drift(rows)->bool`. **`AppliedRow` lives here** (pure layer owns it;
`tracker` imports it).

**`migrate/config.py`** —
`@dataclass MigrateConfig(migrations_dir=MIGRATIONS_DIRNAME,
schema_file=SCHEMA_FILENAME, tracking_schema="dbo", tracking_table="__migrations")`;
`write_config(cfg, root)->Path` (tomlkit, header comment noting creds live in `.env`);
`read_config(root)->MigrateConfig` (tomllib); `resolved_migrations_dir(root,cfg)`,
`resolved_schema_file(root,cfg)`.

**`migrate/initializer.py`** — `init_project(root, *, force=False)->list[Path]`
(copies `_starter/` via the `generate/init_template.py:scaffold` pattern, then
`config.write_config`; raises `FileExistsError` if `migrate.toml` exists and not
`force`).

**`migrate/tracker.py`** (DB; coverage-omit) — `ensure_table(conn,cfg)->None`
(idempotent CREATE of `[schema].[table]`); `applied_versions(conn,cfg)
->dict[str,AppliedRow]`; `record(conn,cfg,m)->None` (no commit);
`unrecord(conn,cfg,version)->None` (no commit). Cursor idiom with `?` params.

**`migrate/runner.py`** (DB; coverage-omit) —
`@dataclass MigrateStep(version,name,direction,status,error="")`;
`@dataclass MigrateResult(steps)` with `@property failed->bool`;
`run_up(conn,cfg,pending,*,continue_on_error=False)->MigrateResult`;
`run_rollback(conn,cfg,applied_migrations,steps=1)->MigrateResult`;
`load_schema(conn,cfg,schema_sql,baseline)->MigrateResult`. Each migration executes
its `split_batches()` batches + tracking insert/delete in **one transaction**
(`conn.commit()` on success, `conn.rollback()` on error). Reuses
`parse/sqlglot_facade.split_batches` and the `restore/runner.py:147-176` loop shape.

**`diff/pipeline.py`** — `build_changes(ds_source, ds_target)->list` (the
table/object/index change computation lifted from `cli.py:159-171`);
`diff_dirs_to_sql(source:Path, target:Path)->str` (= `load_description_set` ×2 →
`build_changes` → `emit_sql`). Does **not** modify the existing `diff` command.

**`cli.py` (T4)** — `migrate_app = typer.Typer(no_args_is_help=True)` +
`app.add_typer(migrate_app, name="migrate")`; subcommands take `-C/--project`
(default `.`). `migrate new` uses **`--from-source` + `--from-target`** options (both
or neither) rather than a tuple `--from-diff` (cleaner Typer ergonomics + path
validation) — calls `diff_dirs_to_sql`. `status` uses `--exit-code`/`--quiet` with
`raise typer.Exit(code=...)` mirroring `version-check`. `down` and `rollback` share
one handler. Dedicated rich printers modeled on `_print_result_list` (`cli.py:34`).

## Per-task verification (each builder runs before reporting done)

- **T1:** `uv run pytest tests/migrate -q` (new unit tests pass) + `uv run ruff check src/tsql_util/migrate tests/migrate` + `uv run ty check`.
- **T2:** `uv run pytest tests/diff/test_pipeline.py -q` + `ruff`/`ty` on the new files.
- **T3:** import-smoke + `uv run ruff check src/tsql_util/migrate` + `uv run ty check` (no unit tests — DB modules are coverage-omitted and exercised by T4's integration test).
- **T4:** `uv run pytest tests/cli/test_migrate_command.py -q`, then the **full gate** `uv run pytest` (≥80% coverage), `uv run ruff check .`, `uv run ty check`. Confirm `pyproject.toml` `[tool.coverage.run] omit` now lists `migrate/tracker.py` + `migrate/runner.py` so the gate stays green.

## End-to-end verification (after all waves)

```sh
uv run tsql-util migrate --help            # group + 7 subcommands present
uv run tsql-util migrate init ./db
uv run tsql-util migrate new add_users     # creates migrations/<ts>_add_users.sql
uv run pytest && uv run ruff check . && uv run ty check
```
DB-touching commands (`up`/`down`/`rollback`/`status`/`load`) are validated by the
opt-in `uv run pytest -m integration --no-cov` suite (needs a live MS SQL per README).

## Execution mechanics (after approval)

1. **task-management skill** → add to `TASKS.md` under **Active**:
   `T1 migrate pure-core`, `T2 diff pipeline`, `T3 migrate DB layer`,
   `T4 migrate CLI + integration` (with the dependency notes above).
2. **Dispatch `builder` agents by wave**, each given: this contracts section, its
   owned-files list, and the source plan path. Wave 1 = T1 ‖ T2 (parallel); Wave 2 =
   T3; Wave 3 = T4. Mark each `TASKS.md` item done as its builder reports green.
3. This realizes the `plan-executer` role (decompose → assign isolated builder tasks →
   coordinate by wave → validate with the full gate).
