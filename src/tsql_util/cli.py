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
) -> None:
    """Parse a directory of .sql DDL files into TOML description files."""
    from tsql_util.parse.orchestrator import parse_directory

    result = parse_directory(ddl_dir, output, db_name=db_name)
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
    from tsql_util.diff.table_diff import diff_tables

    ds_a = load_description_set(a)
    ds_b = load_description_set(b)

    changes = []
    for qn in set(ds_a.tables) | set(ds_b.tables):
        if qn in ds_a.tables and qn in ds_b.tables:
            changes.extend(diff_tables(ds_a.tables[qn], ds_b.tables[qn]))
        elif qn not in ds_a.tables:
            pass  # table added — not emitted as ALTER TABLE yet
        else:
            pass  # table dropped — not emitted yet
    for collection in [ds_a.views, ds_b.views]:
        _ = collection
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
) -> None:
    """Back up a live MS SQL database to a description directory + CSV data."""
    raise typer.Exit(code=1)


@app.command()
def restore(
    desc_dir: Path = typer.Argument(..., exists=True, file_okay=False),
) -> None:
    """Restore a database from a description directory."""
    raise typer.Exit(code=1)


@app.command()
def generate(
    desc_dir: Path = typer.Argument(..., exists=True, file_okay=False),
    template: Path = typer.Option(..., "--template", exists=True, file_okay=False),
    output: Path = typer.Option(..., "-o", "--output", file_okay=False),
) -> None:
    """Render description files through Jinja2 templates."""
    raise typer.Exit(code=1)


@app.command("init-template")
def init_template(
    output: Path = typer.Option(..., "-o", "--output", file_okay=False),
) -> None:
    """Scaffold a minimal example template directory."""
    raise typer.Exit(code=1)
