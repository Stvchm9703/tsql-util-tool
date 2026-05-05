"""Dump table data to CSV files under <desc-dir>/data/."""

from __future__ import annotations

import base64
import csv
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import pyodbc

NULL_SENTINEL = "__NULL__"
DATA_SUBDIR = "data"


def _encode_value(val: Any) -> str:
    if val is None:
        return NULL_SENTINEL
    if isinstance(val, (bytes, bytearray)):
        return base64.b64encode(val).decode("ascii")
    return str(val)


def dump_table(
    conn: "pyodbc.Connection",
    schema: str,
    name: str,
    dest_dir: Path,
    *,
    progress_callback: Any = None,
) -> Path:
    """Stream all rows from one table to a CSV file; return the output path."""
    cur = conn.cursor()
    qname = f"[{schema}].[{name}]"

    cur.execute(f"SELECT COUNT(*) FROM {qname}")
    total: int = cur.fetchone()[0]

    cur.execute(f"SELECT * FROM {qname}")
    col_names = [col[0] for col in cur.description]

    out_dir = dest_dir / DATA_SUBDIR
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{schema}.{name}.csv"

    with out_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(col_names)
        written = 0
        for row in cur:
            writer.writerow([_encode_value(v) for v in row])
            written += 1
            if progress_callback is not None:
                progress_callback(written, total)

    return out_path


def dump_all_tables(
    conn: "pyodbc.Connection",
    tables: list[tuple[str, str]],
    dest_dir: Path,
) -> list[Path]:
    """Dump every (schema, name) pair; show rich progress when available."""
    try:
        from rich.progress import Progress, SpinnerColumn, BarColumn, TaskProgressColumn, TextColumn

        use_rich = True
    except ImportError:
        use_rich = False

    paths: list[Path] = []

    if use_rich:
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
        ) as progress:
            overall = progress.add_task("Dumping tables", total=len(tables))
            for schema, name in tables:
                task = progress.add_task(f"{schema}.{name}", total=100)

                def cb(written: int, total: int, _t=task) -> None:
                    pct = int(written / total * 100) if total else 100
                    progress.update(_t, completed=pct)

                paths.append(dump_table(conn, schema, name, dest_dir, progress_callback=cb))
                progress.advance(overall)
    else:
        for schema, name in tables:
            paths.append(dump_table(conn, schema, name, dest_dir))

    return paths
