from datetime import UTC, datetime
from pathlib import Path

import typer
from dotenv import load_dotenv

from tsql_util.backup import connector, data_dumper, ddl_extractor
from tsql_util.datasync.merge_builder import DataSyncError
from tsql_util.datasync.pipeline import build_datasync_sql
from tsql_util.describe import writer
from tsql_util.diff.loader import load_description_set
from tsql_util.diff.pipeline import build_changes, diff_dirs_to_sql
from tsql_util.diff.sql_emitter import emit_sql
from tsql_util.diff.version import check_versions, extract_schema_version
from tsql_util.generate.context import build_context
from tsql_util.generate.renderer import render_templates
from tsql_util.migrate import config as migrate_config
from tsql_util.migrate import layout as migrate_layout
from tsql_util.migrate import repository, runner, tracker
from tsql_util.migrate.initializer import init_project
from tsql_util.migrate.migration import render_blank, render_with_up
from tsql_util.parse.meta_parser import build_meta
from tsql_util.parse.orchestrator import parse_directory
from tsql_util.parse.view_columns import expand_views
from tsql_util.prisma import build_prisma_schema, emit_prisma
from tsql_util.restore.runner import restore_from_directory
from tsql_util.schema.index import IndexDescription
from tsql_util.schema.meta import SCHEMA_VERSION
from tsql_util.schema.table import TableDescription
from tsql_util.schema.type_ import TableTypeDescription
from tsql_util.schema.view import ViewDescription

app = typer.Typer(
    help="T-SQL DDL parse / diff / backup / template-generate utility.",
    no_args_is_help=True,
)
load_dotenv()


def _print_result_list(
    title: str, rows: list[tuple[str, str, str, str]]
) -> None:
    """Render a result list (kind, name, description_path, error) for a CLI run."""
    if not rows:
        return
    try:
        from rich.console import Console
        from rich.table import Table

        console = Console()
        table = Table(title=title, show_lines=False)
        table.add_column("Kind", style="cyan", no_wrap=True)
        table.add_column("Object", style="bold")
        table.add_column("Description path", overflow="fold")
        table.add_column("Error", style="red", overflow="fold")
        for kind, name, path, err in rows:
            table.add_row(kind, name, path, err or "-")
        console.print(table)
    except ImportError:
        typer.echo(f"\n== {title} ==")
        for kind, name, path, err in rows:
            status = "FAILED" if err else "OK"
            typer.echo(f"  [{status}] {kind} {name}  ->  {path}")
            if err:
                typer.echo(f"      error: {err}")


def _print_migrate_result(result: "runner.MigrateResult") -> None:
    """Render a MigrateResult table (direction, version+name, status, error)."""
    if not result.steps:
        return
    try:
        from rich.console import Console
        from rich.table import Table

        console = Console()
        tbl = Table(title="Migration result", show_lines=False)
        tbl.add_column("Direction", style="cyan", no_wrap=True)
        tbl.add_column("Version", no_wrap=True)
        tbl.add_column("Name", style="bold")
        tbl.add_column("Status", no_wrap=True)
        tbl.add_column("Error", style="red", overflow="fold")
        for step in result.steps:
            status_style = (
                "green" if step.status in ("applied", "rolled_back") else "red"
            )
            tbl.add_row(
                step.direction,
                step.version,
                step.name,
                f"[{status_style}]{step.status}[/{status_style}]",
                step.error or "-",
            )
        console.print(tbl)
    except ImportError:
        typer.echo("\n== Migration result ==")
        for step in result.steps:
            status = "OK" if step.status in ("applied", "rolled_back") else "FAILED"
            typer.echo(
                f"  [{status}] {step.direction} {step.version} {step.name}"
            )
            if step.error:
                typer.echo(f"      error: {step.error}")


def _print_status_rows(rows: "list[repository.StatusRow]") -> None:
    """Render a status table (state, version, name, applied_at)."""
    if not rows:
        return
    try:
        from rich.console import Console
        from rich.table import Table

        state_style = {
            "applied": "green",
            "pending": "yellow",
            "drifted": "red",
            "missing": "magenta",
        }
        console = Console()
        tbl = Table(title="Migration status", show_lines=False)
        tbl.add_column("State", no_wrap=True)
        tbl.add_column("Version", no_wrap=True)
        tbl.add_column("Name", style="bold")
        tbl.add_column("Applied at")
        for row in rows:
            style = state_style.get(row.state, "")
            tbl.add_row(
                f"[{style}]{row.state}[/{style}]" if style else row.state,
                row.version,
                row.name,
                row.applied_at or "-",
            )
        console.print(tbl)
    except ImportError:
        typer.echo("\n== Migration status ==")
        for row in rows:
            typer.echo(
                f"  [{row.state}] {row.version} {row.name}"
                + (f" (applied: {row.applied_at})" if row.applied_at else "")
            )


@app.command()
def parse(
    ddl_dir: Path = typer.Argument(
        ...,
        exists=True,
        file_okay=False,
        metavar="DDL-DIR",
    ),
    output: Path = typer.Option(..., "-o", "--output", file_okay=False),
    db_name: str = typer.Option(
        "DefaultDb", "--db-name", help="Database name to record in meta.toml"
    ),
    pretty_body: bool = typer.Option(
        True,
        "--pretty-body/--no-pretty-body",
        help="Pretty-print view/procedure/function bodies (default: on).",
    ),
    prisma: Path | None = typer.Option(
        None,
        "--prisma",
        help="Also generate a Prisma schema file at PATH (default: off).",
    ),
) -> None:
    """Parse a directory of .sql DDL files into TOML description files."""

    result = parse_directory(
        ddl_dir, output, db_name=db_name, pretty_body=pretty_body
    )
    typer.echo(f"parsed {len(result.objects)} objects to {output}")
    if result.skipped:
        typer.echo(f"skipped {len(result.skipped)} batches:")
        for path, head, reason in result.skipped[:10]:
            typer.echo(f"  {path}: {head!s:.60s} -> {reason}")

    if prisma is not None:
        tables = [o for o in result.objects if isinstance(o, TableDescription)]
        views = [o for o in result.objects if isinstance(o, ViewDescription)]
        table_types = [
            o for o in result.objects if isinstance(o, TableTypeDescription)
        ]
        indexes = [o for o in result.objects if isinstance(o, IndexDescription)]

        schema = build_prisma_schema(tables, views, table_types, indexes)
        text = emit_prisma(schema)
        prisma.parent.mkdir(parents=True, exist_ok=True)
        prisma.write_text(text, encoding="utf-8")
        typer.echo(f"wrote prisma schema to {prisma}")


@app.command()
def diff(
    source: Path = typer.Argument(
        ...,
        exists=True,
        file_okay=False,
        metavar="SOURCE",
        help="Source description dir: the CURRENT db state to migrate FROM.",
    ),
    target: Path = typer.Argument(
        ...,
        exists=True,
        file_okay=False,
        metavar="TARGET",
        help="Target description dir: the DESIRED db state to migrate TO.",
    ),
    output: Path = typer.Option(..., "-o", "--output"),
    strict: bool = typer.Option(
        False,
        "--strict",
        help="Abort if any description file fails to load (avoids spurious DROPs).",
    ),
) -> None:
    """Diff two description directories and emit a migration script.

    The generated SQL migrates SOURCE -> TARGET: run it against the SOURCE
    database to transform it into the TARGET (migrate-to) database. Objects only
    in TARGET are CREATEd; objects only in SOURCE are DROPped.
    """

    ds_source = load_description_set(source)
    ds_target = load_description_set(target)

    # A file that exists but fails to parse is silently absent from its set, which
    # would make the diff treat the object as deleted and emit a spurious DROP with
    # no CREATE. Surface those load failures so the migration is not trusted blindly.
    if ds_source.has_errors or ds_target.has_errors:
        typer.echo(
            "WARNING: some description files failed to load; the migration may contain"
            " spurious DROPs for objects that actually exist.",
            err=True,
        )
        for label, ds in (("SOURCE", ds_source), ("TARGET", ds_target)):
            for path, reason in ds.errors:
                typer.echo(f"  [{label}] {path}: {reason}", err=True)
        if strict:
            raise typer.Exit(code=1)

    changes = build_changes(ds_source, ds_target)

    sql = emit_sql(changes, source_label=str(source), target_label=str(target))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(sql, encoding="utf-8")
    typer.echo(f"wrote migration ({source} -> {target}) to {output}")


@app.command()
def datasync(
    source: Path = typer.Argument(
        ...,
        exists=True,
        file_okay=False,
        metavar="SOURCE",
        help="Source snapshot dir: the CURRENT data (e.g. a `backup` output dir).",
    ),
    target: Path = typer.Argument(
        ...,
        exists=True,
        file_okay=False,
        metavar="TARGET",
        help="Target snapshot dir: the DESIRED data to sync TO.",
    ),
    output: Path = typer.Option(..., "-o", "--output"),
    project: Path = typer.Option(
        Path("."), "-C", "--project", file_okay=False,
        help="Project dir containing migrate.toml with [[data_sync.tables]].",
    ),
) -> None:
    """Generate an upsert-only MERGE script syncing configured tables from CSVs.

    Reads `[[data_sync.tables]]` from the project's migrate.toml, compares
    each table's snapshot CSV in SOURCE vs TARGET, and emits a MERGE (upsert
    only, no deletes) for rows that are new or changed in TARGET.
    """
    cfg = _load_project(project)

    if not cfg.data_sync_tables:
        typer.echo(
            f"No [[data_sync.tables]] configured in {project}'s migrate.toml.",
            err=True,
        )
        raise typer.Exit(code=1)

    try:
        sql = build_datasync_sql(source, target, cfg.data_sync_tables)
    except DataSyncError as exc:
        typer.echo(f"datasync error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(sql, encoding="utf-8")
    typer.echo(f"wrote data sync script ({source} -> {target}) to {output}")


@app.command()
def backup(
    output: Path = typer.Option(..., "-o", "--output", file_okay=False),
    db_name: str = typer.Option(
        "", "--db-name", help="Override database name in meta"
    ),
) -> None:
    """Back up a live MS SQL database to a description directory + CSV data."""

    output.mkdir(parents=True, exist_ok=True)
    parsed_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    backup_entries: list[tuple[str, str, str, str]] = []  # (kind, name, path, error)

    def _safe_write(kind: str, name: str, fn) -> None:
        try:
            path = fn()
            backup_entries.append((kind, name, str(path), ""))
        except Exception as exc:
            backup_entries.append((kind, name, "", str(exc)))

    with connector.connect() as conn:
        tables = ddl_extractor.extract_tables(conn)
        views = ddl_extractor.extract_views(conn)
        procs = ddl_extractor.extract_procedures(conn)
        funcs = ddl_extractor.extract_functions(conn)
        indexes = ddl_extractor.extract_indexes(conn)
        synonyms = ddl_extractor.extract_synonyms(conn)
        alias_types = ddl_extractor.extract_alias_types(conn)
        table_types = ddl_extractor.extract_table_types(conn)

        # Resolve view columns (alias.* / bare * expansion + structured provenance)
        # against the extracted object set before writing them out (design §6).
        # Provenance comes from the AST + catalog — no sys.columns / DMV query.
        expand_views([*tables, *views, *synonyms, *alias_types, *table_types])

        try:
            from rich.progress import (
                BarColumn,
                Progress,
                SpinnerColumn,
                TaskProgressColumn,
                TextColumn,
                TimeElapsedColumn,
            )
            _have_rich = True
        except ImportError:
            _have_rich = False

        total = (
            len(tables) + len(views) + len(procs) + len(funcs)
            + len(indexes) + len(synonyms) + len(alias_types) + len(table_types)
        )

        def _run_writes(update):
            for t in tables:
                update(f"table {t.schema}.{t.name}")
                _safe_write(
                    "table", f"{t.schema}.{t.name}",
                    lambda t=t: writer.write_table(
                        t, output, source_path=output, parsed_at=parsed_at
                    ),
                )
            for v in views:
                update(f"view {v.schema}.{v.name}")
                _safe_write(
                    "view", f"{v.schema}.{v.name}",
                    lambda v=v: writer.write_view(
                        v, output, source_path=output, parsed_at=parsed_at
                    ),
                )
            for p in procs:
                update(f"procedure {p.schema}.{p.name}")
                _safe_write(
                    "procedure", f"{p.schema}.{p.name}",
                    lambda p=p: writer.write_procedure(
                        p, output, source_path=output, parsed_at=parsed_at
                    ),
                )
            for f in funcs:
                update(f"function {f.schema}.{f.name}")
                _safe_write(
                    "function", f"{f.schema}.{f.name}",
                    lambda f=f: writer.write_function(
                        f, output, source_path=output, parsed_at=parsed_at
                    ),
                )
            for i in indexes:
                update(f"index {i.schema}.{i.table}.{i.name}")
                _safe_write(
                    "index", f"{i.schema}.{i.table}.{i.name}",
                    lambda i=i: writer.write_index(
                        i, output, source_path=output, parsed_at=parsed_at
                    ),
                )
            for s in synonyms:
                update(f"synonym {s.schema}.{s.name}")
                _safe_write(
                    "synonym", f"{s.schema}.{s.name}",
                    lambda s=s: writer.write_synonym(
                        s, output, source_path=output, parsed_at=parsed_at
                    ),
                )
            for a in alias_types:
                update(f"type {a.schema}.{a.name}")
                _safe_write(
                    "type", f"{a.schema}.{a.name}",
                    lambda a=a: writer.write_alias_type(
                        a, output, source_path=output, parsed_at=parsed_at
                    ),
                )
            for t in table_types:
                update(f"type {t.schema}.{t.name}")
                _safe_write(
                    "type", f"{t.schema}.{t.name}",
                    lambda t=t: writer.write_table_type(
                        t, output, source_path=output, parsed_at=parsed_at
                    ),
                )

        if _have_rich:
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                BarColumn(),
                TaskProgressColumn(),
                TimeElapsedColumn(),
            ) as progress:
                task = progress.add_task("backup: writing descriptions", total=total)

                def _update(desc: str) -> None:
                    progress.update(task, description=f"backup: {desc}", advance=1)

                _run_writes(_update)
        else:
            _run_writes(lambda _desc: None)

        meta = build_meta(db_name=db_name or "backup", create_database_sql=None)
        writer.write_meta(meta, output)

        table_pairs = [(t.schema, t.name) for t in tables]
        data_dumper.dump_all_tables(conn, table_pairs, output)

    total_objs = len(tables) + len(views) + len(procs) + len(funcs)
    failed_entries = [e for e in backup_entries if e[3]]
    typer.echo(
        f"backup complete: {total_objs} objects to {output}"
        f" ({len(failed_entries)} failed)"
    )
    _print_result_list(
        "Backup result",
        [
            (kind, name, path, err)
            for (kind, name, path, err) in backup_entries
        ],
    )


@app.command()
def restore(
    desc_dir: Path = typer.Argument(..., exists=True, file_okay=False),
    strict: bool = typer.Option(False, "--strict", help="Abort on first error"),
) -> None:
    """Restore a database from a description directory."""

    # conn_str = os.getenv("DATABASE_CONNECTION")
    # print("msg")
    # print(conn_str)

    with connector.connect() as conn:
        result = restore_from_directory(desc_dir, conn, strict=strict)

    typer.echo(
        f"created {len(result.created)} objects, {len(result.failed)} failed"
    )
    _print_result_list(
        "Restore result",
        [
            (e.kind, e.name, e.description_path, e.error)
            for e in result.entries
        ],
    )


@app.command()
def generate(
    desc_dir: Path = typer.Argument(..., exists=True, file_okay=False),
    template: Path = typer.Option(
        ..., "--template", exists=True, file_okay=False
    ),
    output: Path = typer.Option(..., "-o", "--output", file_okay=False),
) -> None:
    """Render description files through Jinja2 templates."""

    ds = load_description_set(desc_dir)
    ctx = build_context(ds)
    written = render_templates(template, ctx, output)
    typer.echo(f"rendered {len(written)} file(s) to {output}")


@app.command("init-template")
def init_template(
    output: Path = typer.Option(..., "-o", "--output", file_okay=False),
) -> None:
    """Scaffold a minimal example template directory."""
    from tsql_util.generate.init_template import scaffold

    written = scaffold(output)
    typer.echo(f"scaffolded {len(written)} template file(s) to {output}")


@app.command("version-check")
def version_check(
    source: Path = typer.Argument(
        ...,
        exists=True,
        file_okay=False,
        metavar="SOURCE",
        help="Source description directory.",
    ),
    target: Path = typer.Argument(
        ...,
        exists=True,
        file_okay=False,
        metavar="TARGET",
        help="Target description directory.",
    ),
) -> None:
    """Compare schema versions between two description directories.

    Reports whether the schema_version recorded in each directory matches the
    tool's current schema version (v{SCHEMA_VERSION}) and whether the two
    directories are consistent with each other.  Exits non-zero when any
    version is unknown or drifts from the current tool version.
    """
    ds_source = load_description_set(source)
    ds_target = load_description_set(target)

    src_ver = extract_schema_version(ds_source)
    tgt_ver = extract_schema_version(ds_target)

    report = check_versions(current=SCHEMA_VERSION, source=src_ver, target=tgt_ver)

    def _fmt(ver: int | None) -> str:
        if ver is None:
            return "unknown (no meta.toml or missing tool section)"
        return str(ver)

    typer.echo(f"Current tool schema version : {report.current}")
    typer.echo(f"Source schema version       : {_fmt(report.source)}")
    typer.echo(f"Target schema version       : {_fmt(report.target)}")
    typer.echo("")

    if report.source_unknown or report.target_unknown:
        if report.source_unknown:
            typer.echo("WARNING: source version is unknown — cannot verify compatibility.")
        if report.target_unknown:
            typer.echo("WARNING: target version is unknown — cannot verify compatibility.")
        raise typer.Exit(code=1)

    if report.versions_match and not report.has_drift:
        typer.echo(f"OK: source and target both match tool version v{report.current}.")
        raise typer.Exit(code=0)

    issues: list[str] = []
    if report.source_drifts:
        issues.append(
            f"DRIFT: source schema_version={report.source} != tool version={report.current}"
        )
    if report.target_drifts:
        issues.append(
            f"DRIFT: target schema_version={report.target} != tool version={report.current}"
        )
    if not report.versions_match:
        issues.append(
            f"MISMATCH: source schema_version={report.source}"
            f" != target schema_version={report.target}"
        )

    for issue in issues:
        typer.echo(issue)

    raise typer.Exit(code=1)


# ---------------------------------------------------------------------------
# migrate sub-command group
# ---------------------------------------------------------------------------

migrate_app = typer.Typer(
    help="Author, apply, and roll back SQL migrations against a live database.",
    no_args_is_help=True,
)
app.add_typer(migrate_app, name="migrate")


def _load_project(project: Path) -> "migrate_config.MigrateConfig":
    """Load migrate.toml from *project*; exit 1 with a message if it is missing."""
    if not migrate_layout.config_path(project).exists():
        typer.echo(
            f"No migrate.toml found in {project}. Run `migrate init` first.",
            err=True,
        )
        raise typer.Exit(code=1)
    return migrate_config.read_config(project)


@migrate_app.command("init")
def migrate_init(
    project: Path = typer.Argument(Path(".")),
    force: bool = typer.Option(False, "--force", help="Overwrite existing config."),
) -> None:
    """Initialise a new migrate project (creates migrate.toml + migrations/)."""
    try:
        written = init_project(project, force=force)
    except FileExistsError as exc:
        typer.echo(
            f"migrate.toml already exists at {exc}. Use --force to overwrite.",
            err=True,
        )
        raise typer.Exit(code=1) from exc
    typer.echo(f"initialised migrate project at {project} ({len(written)} files written)")


@migrate_app.command("new")
def migrate_new(
    name: str = typer.Argument(..., help="Human-readable migration name."),
    project: Path = typer.Option(Path("."), "-C", "--project", file_okay=False),
    from_source: Path | None = typer.Option(
        None,
        "--from-source",
        exists=True,
        file_okay=False,
        help="Source description directory for auto-diff.",
    ),
    from_target: Path | None = typer.Option(
        None,
        "--from-target",
        exists=True,
        file_okay=False,
        help="Target description directory for auto-diff.",
    ),
) -> None:
    """Create a new migration file (blank, or pre-filled from a diff)."""
    cfg = _load_project(project)

    # Validate --from-source / --from-target must be both-or-neither
    if (from_source is None) != (from_target is None):
        typer.echo(
            "Provide both --from-source and --from-target, or neither.",
            err=True,
        )
        raise typer.Exit(code=1)

    version = migrate_layout.make_version()
    filename = migrate_layout.make_filename(version, name)
    mig_dir = migrate_config.resolved_migrations_dir(project, cfg)
    mig_dir.mkdir(parents=True, exist_ok=True)
    dest = mig_dir / filename

    if from_source is not None and from_target is not None:
        sql_body = diff_dirs_to_sql(from_source, from_target)
        content = render_with_up(name, sql_body)
    else:
        content = render_blank(name)

    dest.write_text(content, encoding="utf-8")
    typer.echo(f"created {dest}")


@migrate_app.command("up")
def migrate_up(
    project: Path = typer.Option(Path("."), "-C", "--project", file_okay=False),
    continue_on_error: bool = typer.Option(
        False, "--continue-on-error", help="Apply remaining migrations even if one fails."
    ),
) -> None:
    """Apply all pending migrations."""
    cfg = _load_project(project)
    mig_dir = migrate_config.resolved_migrations_dir(project, cfg)
    migrations = repository.discover_migrations(mig_dir)

    with connector.connect() as conn:
        tracker.ensure_table(conn, cfg)
        applied = tracker.applied_versions(conn, cfg)
        pend = repository.pending(migrations, applied)
        if not pend:
            typer.echo("no pending migrations.")
            return
        result = runner.run_up(conn, cfg, pend, continue_on_error=continue_on_error)

    _print_migrate_result(result)
    if result.failed:
        raise typer.Exit(code=1)


def _do_rollback(project: Path, steps: int) -> None:
    """Shared handler for rollback and down commands."""
    cfg = _load_project(project)
    mig_dir = migrate_config.resolved_migrations_dir(project, cfg)
    migrations = repository.discover_migrations(mig_dir)

    with connector.connect() as conn:
        tracker.ensure_table(conn, cfg)
        applied = tracker.applied_versions(conn, cfg)

        by_version = {m.version: m for m in migrations}

        # Warn about applied versions that have no on-disk file
        missing_files = [v for v in sorted(applied) if v not in by_version]
        for v in missing_files:
            typer.echo(
                f"WARNING: applied version {v} has no migration file on disk.",
                err=True,
            )

        applied_migs = [
            by_version[v] for v in sorted(applied) if v in by_version
        ]
        if not applied_migs:
            typer.echo("nothing to roll back.")
            return

        result = runner.run_rollback(conn, cfg, applied_migs, steps=steps)

    _print_migrate_result(result)
    if result.failed:
        raise typer.Exit(code=1)


@migrate_app.command("rollback")
def migrate_rollback(
    project: Path = typer.Option(Path("."), "-C", "--project", file_okay=False),
    steps: int = typer.Option(1, "--steps", min=1, help="Number of migrations to roll back."),
) -> None:
    """Roll back the most recently applied migration(s)."""
    _do_rollback(project, steps)


@migrate_app.command("down")
def migrate_down(
    project: Path = typer.Option(Path("."), "-C", "--project", file_okay=False),
    steps: int = typer.Option(1, "--steps", min=1, help="Number of migrations to roll back."),
) -> None:
    """Alias for rollback — roll back the most recently applied migration(s)."""
    _do_rollback(project, steps)


@migrate_app.command("status")
def migrate_status(
    project: Path = typer.Option(Path("."), "-C", "--project", file_okay=False),
    exit_code: bool = typer.Option(
        False, "--exit-code", help="Exit 1 if any migration is pending or drifted."
    ),
    quiet: bool = typer.Option(False, "--quiet", help="Suppress the status table."),
) -> None:
    """Show the status of all migrations (applied / pending / drifted / missing)."""
    cfg = _load_project(project)
    mig_dir = migrate_config.resolved_migrations_dir(project, cfg)
    migrations = repository.discover_migrations(mig_dir)

    with connector.connect() as conn:
        tracker.ensure_table(conn, cfg)
        applied = tracker.applied_versions(conn, cfg)

    rows = repository.compute_status(migrations, applied)

    if not quiet:
        _print_status_rows(rows)

    if exit_code:
        raise typer.Exit(code=1 if repository.has_pending_or_drift(rows) else 0)


@migrate_app.command("load")
def migrate_load(
    project: Path = typer.Option(Path("."), "-C", "--project", file_okay=False),
    schema: Path | None = typer.Option(
        None, "--schema", help="Path to schema SQL file (default: from migrate.toml)."
    ),
) -> None:
    """Apply a schema SQL dump and baseline-stamp all migrations as applied."""
    cfg = _load_project(project)
    schema_path = (
        schema
        if schema is not None
        else migrate_config.resolved_schema_file(project, cfg)
    )

    if not schema_path.exists():
        typer.echo(f"Schema file not found: {schema_path}", err=True)
        raise typer.Exit(code=1)

    schema_sql = schema_path.read_text(encoding="utf-8")
    mig_dir = migrate_config.resolved_migrations_dir(project, cfg)
    migrations = repository.discover_migrations(mig_dir)

    with connector.connect() as conn:
        result = runner.load_schema(conn, cfg, schema_sql, migrations)

    _print_migrate_result(result)
    if result.failed:
        raise typer.Exit(code=1)
