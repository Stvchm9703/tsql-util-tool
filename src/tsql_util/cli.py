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
) -> None:
    """Parse a directory of .sql DDL files into TOML description files."""
    typer.echo(f"parse {ddl_dir} -> {output}  (not implemented)")
    raise typer.Exit(code=1)


@app.command()
def diff(
    a: Path = typer.Argument(..., exists=True, file_okay=False),
    b: Path = typer.Argument(..., exists=True, file_okay=False),
    output: Path = typer.Option(..., "-o", "--output"),
) -> None:
    """Diff two description directories; emit ALTER/CREATE/DROP SQL."""
    raise typer.Exit(code=1)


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
