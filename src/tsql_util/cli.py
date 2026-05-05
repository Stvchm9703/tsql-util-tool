from pathlib import Path

import typer

app = typer.Typer(
    help="T-SQL DDL parse / diff / backup / template-generate utility.",
    no_args_is_help=True,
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
) -> None:
    """Parse a directory of .sql DDL files into TOML description files."""
    from tsql_util.parse.orchestrator import parse_directory

    result = parse_directory(ddl_dir, output, db_name=db_name, pretty_body=pretty_body)
    typer.echo(f"parsed {len(result.objects)} objects to {output}")
    if result.skipped:
        typer.echo(f"skipped {len(result.skipped)} batches:")
        for path, head, reason in result.skipped[:10]:
            typer.echo(f"  {path}: {head!s:.60s} -> {reason}")


@app.command()
def diff(
    a: Path = typer.Argument(..., exists=True, file_okay=False),
    b: Path = typer.Argument(..., exists=True, file_okay=False),
    output: Path = typer.Option(..., "-o", "--output"),
) -> None:
    """Diff two description directories; emit ALTER/CREATE/DROP SQL."""
    from tsql_util.diff.index_diff import diff_indexes
    from tsql_util.diff.loader import load_description_set
    from tsql_util.diff.object_diff import diff_objects
    from tsql_util.diff.sql_emitter import emit_sql
    from tsql_util.diff.table_diff import TableAdded, TableDropped, diff_tables

    ds_a = load_description_set(a)
    ds_b = load_description_set(b)

    changes = []
    for qn in set(ds_a.tables) | set(ds_b.tables):
        if qn in ds_a.tables and qn in ds_b.tables:
            changes.extend(diff_tables(ds_a.tables[qn], ds_b.tables[qn]))
        elif qn not in ds_a.tables:
            changes.append(TableAdded(table=ds_b.tables[qn]))
        else:
            changes.append(TableDropped(table=ds_a.tables[qn]))
    changes.extend(diff_objects(ds_a.views, ds_b.views))
    changes.extend(diff_objects(ds_a.procedures, ds_b.procedures))
    changes.extend(diff_objects(ds_a.functions, ds_b.functions))
    changes.extend(diff_indexes(ds_a.indexes, ds_b.indexes))

    sql = emit_sql(changes)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(sql, encoding="utf-8")
    typer.echo(f"wrote migration to {output}")


@app.command()
def backup(
    output: Path = typer.Option(..., "-o", "--output", file_okay=False),
    db_name: str = typer.Option("", "--db-name", help="Override database name in meta"),
) -> None:
    """Back up a live MS SQL database to a description directory + CSV data."""
    from datetime import UTC, datetime

    from tsql_util.backup import connector, ddl_extractor, data_dumper
    from tsql_util.describe import writer
    from tsql_util.parse.meta_parser import build_meta

    output.mkdir(parents=True, exist_ok=True)
    parsed_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    with connector.connect() as conn:
        tables = ddl_extractor.extract_tables(conn)
        views = ddl_extractor.extract_views(conn)
        procs = ddl_extractor.extract_procedures(conn)
        funcs = ddl_extractor.extract_functions(conn)
        indexes = ddl_extractor.extract_indexes(conn)
        synonyms = ddl_extractor.extract_synonyms(conn)
        alias_types = ddl_extractor.extract_alias_types(conn)

        for t in tables:
            writer.write_table(t, output, source_path=output, parsed_at=parsed_at)
        for v in views:
            writer.write_view(v, output, source_path=output, parsed_at=parsed_at)
        for p in procs:
            writer.write_procedure(p, output, source_path=output, parsed_at=parsed_at)
        for f in funcs:
            writer.write_function(f, output, source_path=output, parsed_at=parsed_at)
        for i in indexes:
            writer.write_index(i, output, source_path=output, parsed_at=parsed_at)
        for s in synonyms:
            writer.write_synonym(s, output, source_path=output, parsed_at=parsed_at)
        for a in alias_types:
            writer.write_alias_type(a, output, source_path=output, parsed_at=parsed_at)

        meta = build_meta(db_name=db_name or "backup", create_database_sql=None)
        writer.write_meta(meta, output)

        table_pairs = [(t.schema, t.name) for t in tables]
        data_dumper.dump_all_tables(conn, table_pairs, output)

    total = len(tables) + len(views) + len(procs) + len(funcs)
    typer.echo(f"backup complete: {total} objects to {output}")


@app.command()
def restore(
    desc_dir: Path = typer.Argument(..., exists=True, file_okay=False),
    strict: bool = typer.Option(False, "--strict", help="Abort on first error"),
) -> None:
    """Restore a database from a description directory."""
    from tsql_util.backup import connector
    from tsql_util.restore.runner import restore_from_directory

    with connector.connect() as conn:
        result = restore_from_directory(desc_dir, conn, strict=strict)

    typer.echo(f"created {len(result.created)} objects, {len(result.failed)} failed")
    for qn, err in result.failed:
        typer.echo(f"  FAILED {qn}: {err}")


@app.command()
def generate(
    desc_dir: Path = typer.Argument(..., exists=True, file_okay=False),
    template: Path = typer.Option(..., "--template", exists=True, file_okay=False),
    output: Path = typer.Option(..., "-o", "--output", file_okay=False),
) -> None:
    """Render description files through Jinja2 templates."""
    from tsql_util.diff.loader import load_description_set
    from tsql_util.generate.context import build_context
    from tsql_util.generate.renderer import render_templates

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
