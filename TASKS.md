# Tasks

## Active

## Waiting On

## Someday

- [ ] Wire the Markdown data-dictionary emitter to a `generate --format` CLI flag
- [ ] Auto-repair legacy snapshots whose bodies contain raw `\r`

## Done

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
