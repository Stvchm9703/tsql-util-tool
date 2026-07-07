"""Build an upsert-only MERGE script for one table from snapshot CSVs."""

from __future__ import annotations

import base64
from pathlib import Path

from tsql_util.backup.data_dumper import NULL_SENTINEL
from tsql_util.datasync.csv_loader import csv_path, load_csv_rows
from tsql_util.schema.table import TableDescription

# Substrings of a column's data_type that mean "treat CSV value as base64 bytes,
# emit as a 0x hex literal" rather than a quoted string.
_BINARY_MARKERS = ("binary", "image", "timestamp", "rowversion")


class DataSyncError(Exception):
    """Raised for config/data problems that should abort the CLI with exit 1."""


def _q(ident: str) -> str:
    return f"[{ident}]"


def _is_binary(data_type: str) -> bool:
    dt = data_type.lower()
    return any(marker in dt for marker in _BINARY_MARKERS)


def _format_literal(raw: str | None, data_type: str) -> str:
    """Render one CSV cell as a T-SQL literal (NULL sentinel / quoting / bytes)."""
    if raw is None or raw == NULL_SENTINEL:
        return "NULL"
    if _is_binary(data_type):
        data = base64.b64decode(raw) if raw else b""
        return "0x" + data.hex()
    escaped = raw.replace("'", "''")
    return f"'{escaped}'"


def build_table_merge(
    source_dir: Path,
    target_dir: Path,
    table_desc: TableDescription,
    key_columns: list[str],
) -> str | None:
    """Build the upsert-only MERGE script for one table.

    Compares the SOURCE (current) snapshot CSV to the TARGET (desired) snapshot
    CSV, row by row on ``key_columns``, and emits a MERGE whose ``USING (VALUES
    ...)`` source contains only rows that are new or changed in TARGET. Rows
    identical on both sides are skipped; rows present only in SOURCE are left
    alone (upsert-only — no delete, no ``WHEN NOT MATCHED BY SOURCE``).

    Returns None if no rows in TARGET differ from SOURCE (nothing to sync).
    """
    schema, name = table_desc.schema, table_desc.name

    if not key_columns:
        raise DataSyncError(
            f"table {schema}.{name}: key_columns is required and must be non-empty"
        )

    table_columns = {c.name for c in table_desc.columns}
    missing_keys = [k for k in key_columns if k not in table_columns]
    if missing_keys:
        raise DataSyncError(
            f"table {schema}.{name}: key_columns {missing_keys} not found among"
            " table columns"
        )

    _, source_rows = load_csv_rows(csv_path(source_dir, schema, name))
    _, target_rows = load_csv_rows(csv_path(target_dir, schema, name))

    columns = [c.name for c in table_desc.columns]

    def key_of(row: dict[str, str]) -> tuple[str, ...]:
        return tuple(row.get(k, "") for k in key_columns)

    source_by_key = {key_of(r): r for r in source_rows}

    changed_rows: list[dict[str, str]] = []
    for row in target_rows:
        src_row = source_by_key.get(key_of(row))
        if src_row is not None and all(
            src_row.get(c) == row.get(c) for c in columns
        ):
            continue  # identical on both sides -- nothing to do
        changed_rows.append(row)

    if not changed_rows:
        return None

    col_type = {c.name: c.data_type for c in table_desc.columns}

    values_rows = [
        "    ({})".format(
            ", ".join(_format_literal(row.get(c), col_type[c]) for c in columns)
        )
        for row in changed_rows
    ]
    values_clause = ",\n".join(values_rows)

    src_cols = ", ".join(_q(c) for c in columns)
    on_clause = " AND ".join(f"tgt.{_q(k)} = src.{_q(k)}" for k in key_columns)

    non_key_cols = [c for c in columns if c not in key_columns]
    insert_cols = ", ".join(_q(c) for c in columns)
    insert_vals = ", ".join(f"src.{_q(c)}" for c in columns)

    identity_col = next(
        (c.name for c in table_desc.columns if c.identity is not None), None
    )
    needs_identity = identity_col is not None and identity_col in columns

    tgt_qname = f"{_q(schema)}.{_q(name)}"

    lines: list[str] = []
    if needs_identity:
        lines.append(f"SET IDENTITY_INSERT {tgt_qname} ON;")
        lines.append("GO")

    lines.append(f"MERGE {tgt_qname} AS tgt")
    lines.append(f"USING (VALUES\n{values_clause}\n) AS src({src_cols})")
    lines.append(f"ON {on_clause}")

    if non_key_cols:
        update_set = ", ".join(f"tgt.{_q(c)} = src.{_q(c)}" for c in non_key_cols)
        update_diff = " OR ".join(
            f"(tgt.{_q(c)} <> src.{_q(c)}"
            f" OR (tgt.{_q(c)} IS NULL AND src.{_q(c)} IS NOT NULL)"
            f" OR (tgt.{_q(c)} IS NOT NULL AND src.{_q(c)} IS NULL))"
            for c in non_key_cols
        )
        lines.append(f"WHEN MATCHED AND ({update_diff}) THEN")
        lines.append(f"  UPDATE SET {update_set}")

    lines.append("WHEN NOT MATCHED THEN")
    lines.append(f"  INSERT ({insert_cols})")
    lines.append(f"  VALUES ({insert_vals})")
    lines.append(";")

    if needs_identity:
        lines.append("GO")
        lines.append(f"SET IDENTITY_INSERT {tgt_qname} OFF;")
        lines.append("GO")

    return "\n".join(lines)
