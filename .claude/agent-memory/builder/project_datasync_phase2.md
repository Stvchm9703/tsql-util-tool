---
name: project_datasync_phase2
description: tsql-util-tool data-sync-migration Task4 phase breakdown and sql_emitter.py shared-file conflict
metadata:
  type: project
---

The `data-sync-migration` plan (docs/plans/data-sync-migration.md) is broken into
Task4 phase docs under docs/tasks/Task4_ph*.md, tracked in TASKS.md. Several
phase tasks edit the same file `src/tsql_util/diff/sql_emitter.py`:
Task4_ph2 (ALTER VIEW + GO separators) and Task4_ph3 (type diffing) both touch
it, and ph2 is meant to land first per its own doc ("should land before
Task4_ph3_diff_type_diffing").

Task4_ph2 implementation (completed 2026-07-08): renamed `_is_routine` to
`_supports_alter` in sql_emitter.py, extended it to include `ViewDescription`
(alongside Procedure/Function), and appended `"\nGO"` to any CREATE/ALTER
module-body statement (view/procedure/function) so each lands alone in its
own T-SQL batch — required because `split_batches` in
`parse/sqlglot_facade.py` splits on line-anchored `GO`.

**Why:** SQL Server requires CREATE/ALTER VIEW/PROC/FUNCTION statements to be
the only statement in their batch; the emitter previously did DROP+CREATE for
changed views (bottom-of-script) and packed 30+ CREATE VIEW statements into
one batch, which SQL Server rejects.

**How to apply:** When touching sql_emitter.py for later Task4 phases (ph3
type diffing, ph4 type swap, ph5 datasync command), check whether ph2's
`_supports_alter` / GO-emission logic already landed — grep for
`_supports_alter` and `"\nGO"` in the file before assuming the old
`_is_routine` name or DROP+CREATE-for-views behavior still exists.
