# Tasks

## Active

**Feature: Fix backup/diff pipeline + type handling & data sync** — plan [`docs/plans/data-sync-migration.md`](docs/plans/data-sync-migration.md)

## Waiting On

## Someday

- [ ] Wire the Markdown data-dictionary emitter to a `generate --format` CLI flag
- [ ] Auto-repair legacy snapshots whose bodies contain raw `\r`

## Done

**Feature: Fix backup/diff pipeline + type handling & data sync** — plan [`docs/plans/data-sync-migration.md`](docs/plans/data-sync-migration.md)

- [x] ~~**Task4_ph1 — Backup: export table (TVP) types** - `ddl_extractor.extract_table_types` + `cli.backup` wiring via `writer.write_table_type`. [`docs/tasks/Task4_ph1_backup_export_table_types.md`](docs/tasks/Task4_ph1_backup_export_table_types.md). _Phase 1, foundational, no deps._~~ (2026-07-08) — gate green: 395 passed @ 84.98% coverage
- [x] ~~**Task4_ph2 — Diff: suppress auto-hash-named constraint diffs** - one-sided `PK/FK/UQ/DF/CK__…__hash` suppression in `table_diff.diff_tables`. [`docs/tasks/Task4_ph2_diff_suppress_autoname_constraints.md`](docs/tasks/Task4_ph2_diff_suppress_autoname_constraints.md). _Phase 2, parallel, no code deps._~~ (2026-07-08) — gate green: 398 passed @ 85.01% coverage
- [x] ~~**Task4_ph2 — Diff: ALTER VIEW + GO separators** - `_is_routine`→`_supports_alter` incl. views; `GO` after each module body in `sql_emitter.emit_sql`. [`docs/tasks/Task4_ph2_diff_alter_view_and_go.md`](docs/tasks/Task4_ph2_diff_alter_view_and_go.md). _Phase 2, lands before ph3 (same file)._~~ (2026-07-08) — gate green: 400 passed @ 84.89% coverage
- [x] ~~**Task4_ph3 — Diff: type diffing (CREATE/DROP TYPE) + pipeline wiring** - new `diff/type_diff.py`, emitter `_create_type`/`_drop_type`, wire into `build_changes`, refactor `cli.diff`. [`docs/tasks/Task4_ph3_diff_type_diffing.md`](docs/tasks/Task4_ph3_diff_type_diffing.md). _Phase 3, depends on ph1 + ph2 (view/GO)._~~ (2026-07-08) — gate green: 420 passed @ 85.54% coverage
- [x] ~~**Task4_ph4 — Diff: 5-step type swap for dependent routines** - `TypeSwap` in `build_changes`; contiguous GO-separated swap block in `emit_sql` + dedupe. [`docs/tasks/Task4_ph4_diff_type_swap.md`](docs/tasks/Task4_ph4_diff_type_swap.md). _Phase 4, depends on ph3._~~ (2026-07-08) — gate green: 424 passed @ 85.73% coverage
- [x] ~~**Task4_ph5 — Data sync: `datasync` command + doc** - `data_sync.tables` config, new `datasync/` module (CSV→upsert-only MERGE), CLI, `docs/data-sync-plan.md`. [`docs/tasks/Task4_ph5_datasync_command.md`](docs/tasks/Task4_ph5_datasync_command.md). _Phase 5, depends on ph1; parallel to ph2–4._~~ (2026-07-08) — gate green: 436 passed @ 86.05% coverage
- [x] ~~**Task4_ph6 — Gate + verification** - full `uv run pytest`, offline e2e diff on `samples/EPOS_{DEV,SIT}__260630_1808`, datasync e2e. [`docs/tasks/Task4_ph6_gate_verification.md`](docs/tasks/Task4_ph6_gate_verification.md). _Phase 6, depends on all._~~ (2026-07-08) — full suite 436 passed @ 86.05%; offline e2e diff + datasync e2e verified clean; one source-data quirk filed to `docs/issues/issue-tracker.md`

**Feature: View column resolution & provenance** — design [`docs/superpowers/specs/2026-06-22-view-column-resolution-design.md`](docs/superpowers/specs/2026-06-22-view-column-resolution-design.md) · branch `feature/view-column-provenance`

- [x] ~~**T1 — Data model + serialization migration** - `schema/view.py` (`ViewColumn`, `columns` → `list[ViewColumn]`), `describe/{writer,reader}.py` (`[[view.columns]]` array-of-tables + legacy `list[str]` compat), bump `schema_version` 1→2 (both constants), migrate `prisma/mapper.py` + `generate/context.py`. _Wave 1, foundational._~~ (2026-06-23)
- [x] ~~**T2 — AST resolver module** - NEW `parse/view_columns.py` (`build_catalog`, `resolve_view_columns`, `expand_views`) + `tests/parse/test_view_columns.py` (17 tests, every §10 case). Alias→source resolution, synonym follow + warn, view-of-view topo order, never-crash fallback. _Wave 2, depends on T1._~~ (2026-06-23)
- [x] ~~**T3 — Pipeline wiring + integration** - swap `orchestrator._expand_view_stars` → `expand_views` (old fn deleted), wire `expand_views` into `cli.py backup`, confirm `diff/{loader,object_diff}` diff views by body only (§8, no change), integration fixture in `tests/integration/test_snapshot_parse.py`. _Wave 3, depends on T2._~~ (2026-06-23)
- [x] ~~**Gate** — `uv run pytest` 393 passed @ 85.10% coverage; `ruff check` / `ruff format --check` / `ty check` clean on all changed files (repo-wide pre-existing lint noise unchanged).~~ (2026-06-23)

**Feature: `migrate` command group** — design `validated-sauteeing-teapot.md` + execution/contracts `migration-command.md`

- [x] ~~**T1 — migrate pure-core** - `migrate/{__init__,layout,migration,repository,config,initializer}.py` + `_starter/*` + `tests/migrate/*` (offline unit-tested). _Wave 1, no deps._~~ (2026-06-20)
- [x] ~~**T2 — diff pipeline** - `diff/pipeline.py` (`build_changes`, `diff_dirs_to_sql`) + `tests/diff/test_pipeline.py`. _Wave 1, independent._~~ (2026-06-20)
- [x] ~~**T3 — migrate DB layer** - `migrate/{tracker,runner}.py` (tracking table + transactional up/rollback/load). _Wave 2, depends on T1._~~ (2026-06-20)
- [x] ~~**T4 — migrate CLI + integration** - `cli.py` group + 7 subcommands, `pyproject.toml` coverage omit, `tests/cli/test_migrate_command.py`, `tests/integration/test_migrate_apply.py`. _Wave 3, depends on T1+T2+T3._~~ (2026-06-20) — gate green: 373 passed @ 84.9% coverage, ruff clean on T4 files

- [x] ~~**Merge `feat/parse-diff-improvements` → `master`** — integration landed; `master` now at `c66f899`, full suite 308 passed @ 86% coverage~~ (2026-06-20)
- [x] ~~**T1 — Clean proc/func/view bodies before write** (blank-line collapse + CR-safe writer guard); `body_format.py`, `writer.py`~~ (2026-06-20)
- [x] ~~**T2 — Structural constraint identity + richer column ALTER** (ignore auto hash names); `table_diff.py`, `sql_emitter.py`~~ (2026-06-20)
- [x] ~~**T3 — Diff loader robustness** — `DescriptionSet.errors` surfaces parse failures instead of phantom DROPs; wired a WARNING + `--strict` into `diff`~~ (2026-06-20)
- [x] ~~**T4 — Schema `version-check` command** vs `meta.schema_version` / `SCHEMA_VERSION`~~ (2026-06-20)
- [x] ~~**T5 — Markdown data-dictionary generation target** (`emit_data_dictionary`)~~ (2026-06-20)

- [x] ~~**TaskA_Prisma_Model_Dataclasses** - intermediate AST dataclasses `src/tsql_util/prisma/model.py`~~ (2026-06-19)
- [x] ~~**TaskB_Prisma_Type_Map** - `map_type` per §6; `tests/prisma/test_type_map.py` (38 passing)~~ (2026-06-19)
- [x] ~~**TaskC_Prisma_Mapper** - `build_prisma_schema` per §7–§10; `tests/prisma/test_mapper.py` (18 passing)~~ (2026-06-19)
- [x] ~~**TaskD_Prisma_Emitter** - `emit_prisma` per §5 + ordering §7; `tests/prisma/test_emitter.py` (9 passing)~~ (2026-06-19)
- [x] ~~**TaskE_Prisma_CLI_Wiring** - exports + `--prisma` flag on `parse` per §4; `tests/cli/test_parse_command.py` (8 passing)~~ (2026-06-19)
