# Task 4.ph6 — Gate + verification

## Objective

Final centralized validation after all Phase 1–5 tasks land. Confirm the full suite is
green, run the offline end-to-end diff on the existing sample snapshots, and run the
`datasync` end-to-end. Plan "Verification" section.

**Depends on:** all of Phase 1–5 (`Task4_ph1` … `Task4_ph5`). Phase 6 — final.

---

## Target Files

- (no product code) — verification + gate only. Any failure is filed to
  `docs/issues/issue-tracker.md`, not silently patched.

---

## Required Behaviors / Verification Steps

1. **Full suite** — `uv run pytest`: green. Green gate = no new regressions vs the
   dirty baseline and coverage ≥ 80% (ruff/ty are dirty at baseline; require no *new*
   lint regressions on changed files, not a clean repo). See
   `.claude/agent-memory/plan-executer/project_repo_lint_baseline.md`.
2. **Offline e2e diff** (no DB):
   `uv run tsql-util diff samples/EPOS_DEV__260630_1808 samples/EPOS_SIT__260630_1808 -o /tmp/mig_check.sql`
   — confirm:
   - no one-sided `FK__…__hash` DROP/ADD noise (Task4_ph2 constraints)
   - changed views emitted as `ALTER VIEW` with `GO` (Task4_ph2 view/GO)
   - script batches cleanly via `split_batches`
   - TVP/alias type changes appear as CREATE/DROP TYPE or a 5-step swap block
     (Task4_ph3 / Task4_ph4)
3. **datasync e2e** — run `datasync` against the two existing snapshot dirs with a
   `[data_sync]` entry for a small config table; confirm a valid upsert-only MERGE
   script (Task4_ph5).
4. **Live-DB checks** (`backup` now writes `types/*.toml` for TVPs; applying the
   migration) require EPOS_DEV/SIT connections and are left to the user — note, do not
   attempt.

## Steps
- [ ] Run full `uv run pytest`; record pass count + coverage.
- [ ] Run the offline e2e diff; eyeball the 4 assertions above.
- [ ] Run the datasync e2e; eyeball the MERGE output.
- [ ] File any mismatch to `docs/issues/issue-tracker.md`; otherwise mark all Phase
      1–5 tasks done in TASKS.md.

## Suggested Commit
```bash
git commit -m "chore: verify data-sync-migration feature (full suite + offline e2e)"
```
