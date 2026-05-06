# Notes: restore/backup progress + result list

## Scope
Add to restore + backup:
- Rich progress bar showing the current object being processed.
- Final result list: object name, description file path, error reason.

## Key files
- `src/tsql_util/restore/runner.py` — main restore loop; lacks any progress bar today.
- `src/tsql_util/backup/data_dumper.py` — already has rich Progress for CSV dumps.
- `src/tsql_util/cli.py` — `backup` and `restore` commands; emit terse summaries today.
- `src/tsql_util/describe/layout.py` — `table_path / view_path / ...` helpers map (schema, name) → description toml path.

## Design choices
- New dataclass `RestoreEntry(name, description_path, kind, status, error)` for unified result reporting.
- Keep legacy `RestoreResult.created` / `failed` / `rows_loaded` fields → existing test (`tests/restore/test_runner.py`) only asserts they are lists.
- Use `rich.progress.Progress` if importable; otherwise no-op fallback (mirrors `data_dumper.dump_all_tables`).
- For CLI `restore` and `backup`, render the result list via `rich.table.Table` when available, else plain `typer.echo`.
- Description path for restore: resolved via `layout.*_path(desc_dir, schema, name)`.
- Description path for backup: same — use the just-written toml file path returned from `writer.write_*`.

## Test impact
- `tests/restore/test_runner.py` (integration, requires live DB) only checks `result.created` & `result.failed` → preserved.
- No unit-test fixtures; safe change.
