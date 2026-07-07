"""Load snapshot CSVs written by `backup/data_dumper.py`."""

from __future__ import annotations

import csv
from pathlib import Path

from tsql_util.backup.data_dumper import DATA_SUBDIR


class CsvLoadError(Exception):
    """Raised when a table's snapshot CSV cannot be found or read."""


def csv_path(desc_dir: Path, schema: str, name: str) -> Path:
    """Return the expected CSV path for a table within a snapshot/description dir."""
    return desc_dir / DATA_SUBDIR / f"{schema}.{name}.csv"


def load_csv_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    """Read a snapshot CSV; return (header, rows) with rows as raw string dicts.

    Values are returned exactly as written by ``data_dumper`` (the
    ``__NULL__`` sentinel for NULLs, base64 text for bytes) — no decoding
    happens here so callers can compare raw strings for row-equality.
    """
    if not path.exists():
        raise CsvLoadError(f"CSV not found: {path}")

    with path.open("r", newline="", encoding="utf-8") as fh:
        reader = csv.reader(fh)
        try:
            header = next(reader)
        except StopIteration:
            return [], []
        rows = [dict(zip(header, row, strict=False)) for row in reader]

    return header, rows
