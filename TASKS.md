# Tasks

## Active

Plan: parallel builder lanes with **disjoint file ownership** (no two active tasks edit the
same file) so they can be built concurrently in isolated worktrees and merged sequentially.
Evidence gathered from `samples/snapshot-260618_1838_DEV` / `_SIT` and `sample_diff/mig-260618.sql`.

- [ ] **T1 — Clean procedure/function/view bodies before write (Feature 1 + Roadmap "structural body re-indentation")**
  - Owns: `src/tsql_util/parse/body_format.py`, `src/tsql_util/describe/writer.py`,
    `tests/parse/test_body_format.py`, `tests/describe/test_writer.py`
  - Problem: every sampled proc body carries raw `\r`; multiple consecutive blank lines and
    trailing whitespace leak into the TOML. `normalize_whitespace` strips CRLF but does not
    collapse blank-line runs, and the writer has no final safety net.
  - Do: collapse runs of ≥2 blank lines to one; guarantee no `\r`/trailing ws per line; harden
    `_structural_reindent`; add a writer-level guard so a body can NEVER produce illegal TOML.

- [ ] **T2 — Constraint identity + richer column ALTER (Feature 3 + Roadmap "richer column ALTER strategies")**
  - Owns: `src/tsql_util/diff/table_diff.py`, `src/tsql_util/diff/sql_emitter.py`,
    `tests/diff/test_table_diff.py`, `tests/diff/test_sql_emitter.py`
  - Problem: constraints are matched by `con.name`, but SQL Server auto-generates hashed names
    (`PK__CashCoun__3214EC07CF287F50`, `FK__CashCount__Devic__272FB2E8`) that differ per env →
    false DROP+ADD.
  - Do: match constraints by a **structural key** (type + ordered columns + fk target + check
    expression + clustered), not by name; only emit drop/add on real structural change. Add
    column-alter detail: nullability, default add/drop, type widening as distinct statements.

- [ ] **T3 — Diff loader robustness / phantom-drop fix (Feature 2)**
  - Owns: `src/tsql_util/diff/loader.py`, `tests/diff/test_loader.py`
  - Problem: `usp_CreateMembership` exists in BOTH snapshots, yet the migration only DROPs it.
    Root cause: the SIT TOML fails to parse (raw `\r`), and `except Exception: pass` makes the
    object vanish from the target set → diff classifies it as dropped → destructive `DROP` with
    no `CREATE`/`ALTER`.
  - Do: stop swallowing load errors. Record per-file load failures on `DescriptionSet`; a file
    that EXISTS but fails to parse must not be treated as a missing object. Surface the errors
    (collection + count) so callers can warn/abort. Do NOT edit `cli.py` (integration handles wiring).

- [ ] **T4 — Schema version check (Roadmap "version check & meta.schema_version tooling")**
  - Owns: new `src/tsql_util/diff/version.py`, `src/tsql_util/schema/meta.py`,
    `src/tsql_util/cli.py`, `tests/diff/test_version.py`
  - Do: compare `meta.schema_version` between two description sets and against the tool's current
    `SCHEMA_VERSION`; expose a `version-check` CLI subcommand that reports match / drift / unknown.
    This is the ONLY active task permitted to edit `cli.py`.

- [ ] **T5 — Additional generation target beyond Prisma (Roadmap "additional generation targets")**
  - Owns: `src/tsql_util/generate/` (new emitter module + register in `generate/__init__`),
    `tests/generate/` (new test module)
  - Do: add one new offline generation target (e.g. a Markdown data-dictionary emitter) driven by
    the existing `DescriptionSet`/context. Do NOT edit `cli.py` (T4 owns it; integration wires it).

## Waiting On

## Someday

## Done

- [x] ~~**TaskA_Prisma_Model_Dataclasses** - intermediate AST dataclasses `src/tsql_util/prisma/model.py`~~ (2026-06-19)
- [x] ~~**TaskB_Prisma_Type_Map** - `map_type` per §6; `tests/prisma/test_type_map.py` (38 passing)~~ (2026-06-19)
- [x] ~~**TaskC_Prisma_Mapper** - `build_prisma_schema` per §7–§10; `tests/prisma/test_mapper.py` (18 passing)~~ (2026-06-19)
- [x] ~~**TaskD_Prisma_Emitter** - `emit_prisma` per §5 + ordering §7; `tests/prisma/test_emitter.py` (9 passing)~~ (2026-06-19)
- [x] ~~**TaskE_Prisma_CLI_Wiring** - exports + `--prisma` flag on `parse` per §4; `tests/cli/test_parse_command.py` (8 passing)~~ (2026-06-19)
