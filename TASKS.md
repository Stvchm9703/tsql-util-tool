# Tasks

## Active

(none — T1–T5 integrated on branch `feat/parse-diff-improvements`; `master` untouched)

## Waiting On

- [ ] **Review & merge `feat/parse-diff-improvements` → `master`** - for Steven
  - 5 builder branches + WIP checkpoint integrated; full suite 308 passed @ 86% coverage.

## Someday

- [ ] Wire the Markdown data-dictionary emitter to a `generate --format` CLI flag
- [ ] Auto-repair legacy snapshots whose bodies contain raw `\r`

## Done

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
