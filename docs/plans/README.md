# tsql-util — Implementation Roadmap

This directory holds executable plans for every phase of the project. Each phase produces working, testable software on its own. The phases run sequentially because each one consumes the description format produced by P1.

## Status (as of branch `feat/p1-parse-description`)

| Phase | Description | Status |
|---|---|---|
| **P1** | Parse `.sql` DDL → TOML description files | ✅ Shipped (14 tasks, 77 unit tests, 88% coverage) |
| **P1.5** | Parser hardening for the legacy snapshot | 📋 [Plan](./P1.5-parser-hardening.md) — 4 tasks, ~1 day |
| **P2** | Diff two description sets → ALTER/CREATE/DROP SQL | 📋 [Plan](./P2-diff-migration.md) — 6 tasks |
| **P3** | Backup live MS SQL DB → description + CSV (deferred) | 📋 [Plan](./P3-backup-restore.md) — 5 tasks (gated on Docker MS SQL `.env`) |
| **P4** | Render description through Jinja2 templates → DBO files | 📋 [Plan](./P4-generate-template.md) — 5 tasks |
| **Appendix** | Stateful migration workflow (future, informational) | 📖 [Notes](./appendix-stateful-migration.md) |

## Recommended order

1. **P1.5 first** — fixes parser bugs surfaced by the user's real 7000-line snapshot. Without it, P2 will silently mis-emit migrations on the legacy corpus (objects missing from the description set look like "drops" to the diff engine).
2. **P2 next** — the highest-value capability after parse. Stateless diff is what your team uses to catch schema drift today; this automates it.
3. **P4 in parallel-or-after** — independent of P3. Lets you generate C#/Python DAOs and Markdown docs from descriptions without needing a live DB.
4. **P3 last** — gated on user providing a Docker MS SQL 2017 image and `.env` credentials. Until then, the modules can be written and unit-tested with mock cursors, but integration tests stay skipped.

## How each plan is structured

Every plan file follows the same shape:

- **Goal** — one sentence, what this phase produces.
- **Architecture** — 2-3 sentences, the design.
- **File structure** — exact paths to create/modify.
- **Task breakdown** — numbered tasks (each ~one commit), with:
  - Files touched
  - Failing test (TDD red)
  - Implementation sketch (TDD green)
  - Commit message

Tasks are dispatchable to subagents using `superpowers:subagent-driven-development` (the same flow used through P1).

## Reading order for review

If you only have time to read one file, start with [P2-diff-migration.md](./P2-diff-migration.md) — that's the next phase and the highest-value follow-on to P1.

If you want to see what's queued for parser quality, read [P1.5-parser-hardening.md](./P1.5-parser-hardening.md).

If you want the long-term picture, skim each phase file in order.

## Conventions (apply across all plans)

- TDD: Red → Green → Refactor → Commit. One commit per task.
- Conventional Commits: `feat:` / `fix:` / `test:` / `chore:` / `docs:`.
- Coverage gate stays at 80% on `src/tsql_util/`.
- Lint: `ruff check . && ruff format --check .` clean before each commit.
- No `--no-verify`, no scope creep. If a task needs to grow, raise it as `DONE_WITH_CONCERNS` rather than expanding silently.
