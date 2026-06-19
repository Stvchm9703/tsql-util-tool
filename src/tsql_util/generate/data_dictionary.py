"""Markdown data-dictionary emitter.

Turns a :class:`~tsql_util.diff.loader.DescriptionSet` into a
human-readable Markdown document with table column details and listings
of views, stored procedures, and functions.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from tsql_util.diff.loader import DescriptionSet


def emit_data_dictionary(ds: DescriptionSet) -> str:
    """Return a Markdown string describing *ds*.

    Output is deterministic: objects are sorted by their qualified name so
    repeated calls with the same input always produce identical text.

    Args:
        ds: A populated (or empty) :class:`DescriptionSet`.

    Returns:
        A UTF-8-safe Markdown string.
    """
    lines: list[str] = []

    # ------------------------------------------------------------------ #
    # Top-level heading                                                    #
    # ------------------------------------------------------------------ #
    db_name = ds.meta.name if ds.meta is not None else "Database"
    lines.append(f"# {db_name}")
    lines.append("")

    # ------------------------------------------------------------------ #
    # Tables                                                               #
    # ------------------------------------------------------------------ #
    lines.append("## Tables")
    lines.append("")

    for _key, table in sorted(ds.tables.items()):
        lines.append(f"### {table.schema}.{table.name}")
        lines.append("")
        lines.append("| Column | Type | Nullable | Default |")
        lines.append("| --- | --- | --- | --- |")
        for col in table.columns:
            nullable_str = "YES" if col.nullable else "NO"
            default_str = col.default if col.default is not None else "-"
            lines.append(f"| {col.name} | {col.data_type} | {nullable_str} | {default_str} |")
        lines.append("")

    # ------------------------------------------------------------------ #
    # Views                                                                #
    # ------------------------------------------------------------------ #
    lines.append("## Views")
    lines.append("")
    for _key, view in sorted(ds.views.items()):
        lines.append(f"- {view.schema}.{view.name}")
    lines.append("")

    # ------------------------------------------------------------------ #
    # Stored Procedures                                                    #
    # ------------------------------------------------------------------ #
    lines.append("## Stored Procedures")
    lines.append("")
    for _key, proc in sorted(ds.procedures.items()):
        lines.append(f"- {proc.schema}.{proc.name}")
    lines.append("")

    # ------------------------------------------------------------------ #
    # Functions                                                            #
    # ------------------------------------------------------------------ #
    lines.append("## Functions")
    lines.append("")
    for _key, func in sorted(ds.functions.items()):
        lines.append(f"- {func.schema}.{func.name}")
    lines.append("")

    return "\n".join(lines)
