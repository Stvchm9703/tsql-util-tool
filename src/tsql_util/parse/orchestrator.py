"""Walk a directory of .sql files, parse each, write description files."""

from __future__ import annotations

import contextlib
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlglot import expressions as exp

from tsql_util.describe import writer
from tsql_util.parse.dependency import build_dependency_graph, topological_order
from tsql_util.parse.function_parser import parse_function_text
from tsql_util.parse.index_parser import parse_index
from tsql_util.parse.meta_parser import build_meta
from tsql_util.parse.procedure_parser import parse_procedure_text
from tsql_util.parse.sql_loader import discover_sql_files, read_sql_file
from tsql_util.parse.sqlglot_facade import parse_statements, split_batches
from tsql_util.parse.synonym_parser import parse_synonym
from tsql_util.parse.table_parser import parse_table, prepare_table_sql
from tsql_util.parse.type_parser import parse_type
from tsql_util.parse.view_parser import parse_view_text


@dataclass
class ParseResult:
    objects: list[Any]
    create_database_sql: str | None
    skipped: list[tuple[Path, str, str]]  # (path, batch_first_120, reason)


# Matches the object kind for both CREATE and ALTER (incl. CREATE OR ALTER) heads,
# so `alter procedure` / `alter function` / `alter view` route to the body-preserving
# parsers instead of falling through to sqlglot (which can't structurally parse them).
_RE_KIND_HEAD = re.compile(r"^\s*(?:create|alter)\s+(?:or\s+alter\s+)?(\w+)", re.IGNORECASE)


def parse_directory(
    ddl_dir: Path,
    output: Path,
    db_name: str,
    *,
    show_progress: bool = True,
    pretty_body: bool = True,
) -> ParseResult:
    """Walk ddl_dir, parse all .sql files, write TOML description files under output."""
    files = discover_sql_files(ddl_dir)
    objects: list[Any] = []
    create_db_sql: str | None = None
    skipped: list[tuple[Path, str, str]] = []

    # Only show progress when stdout is a real terminal (suppresses escape codes in tests).
    use_progress = show_progress and sys.stdout.isatty()

    if use_progress:
        from rich.progress import Progress

        progress: Any = Progress()
        task_id = progress.add_task(f"Parsing {len(files)} files", total=max(len(files), 1))
        progress.start()
    else:
        progress = None

    try:
        for path in files:
            text = read_sql_file(path)
            for batch in split_batches(text):
                result = _dispatch_batch(batch, pretty=pretty_body)
                if isinstance(result, _CreateDatabase):
                    create_db_sql = batch
                elif isinstance(result, _Skipped):
                    skipped.append((path, batch[:120].replace("\n", " "), result.reason))
                elif result is not None:
                    objects.append(result)
            if progress is not None:
                progress.advance(task_id)
    finally:
        if progress is not None:
            progress.stop()

    # Resolve `tbl.*` in view column lists against the parsed tables (FR-2 step 4).
    _expand_view_stars(objects)

    # Write each parsed object via the right writer.
    output.mkdir(parents=True, exist_ok=True)
    parsed_at = build_meta(db_name="_", create_database_sql=None).tool.backup_time
    for obj in objects:
        _write_object(obj, output, parsed_at=parsed_at)

    # Build & write meta last.
    meta = build_meta(db_name=db_name, create_database_sql=create_db_sql)
    writer.write_meta(meta, output)

    # Build dep graph (used today only to surface cycle warnings; future tasks consume it).
    g = build_dependency_graph(objects)
    with contextlib.suppress(Exception):
        topological_order(g)

    return ParseResult(objects=objects, create_database_sql=create_db_sql, skipped=skipped)


@dataclass
class _CreateDatabase:
    pass


@dataclass
class _Skipped:
    reason: str


def _dispatch_batch(batch: str, *, pretty: bool = True) -> Any:
    """Decide which parser handles this batch.

    Returns a parsed object, _CreateDatabase, or _Skipped.
    """
    head_match = _RE_KIND_HEAD.match(batch)
    head = head_match.group(1).upper() if head_match else ""

    if head == "DATABASE":
        return _CreateDatabase()

    # Body-preserving parsers take raw text — handle before AST inspection.
    if head == "VIEW":
        try:
            return parse_view_text(batch, pretty=pretty)
        except Exception as e:  # noqa: BLE001
            return _Skipped(f"view parse error: {e}")
    if head in ("PROCEDURE", "PROC"):
        try:
            return parse_procedure_text(batch, pretty=pretty)
        except Exception as e:  # noqa: BLE001
            return _Skipped(f"procedure parse error: {e}")
    if head == "FUNCTION":
        try:
            return parse_function_text(batch, pretty=pretty)
        except Exception as e:  # noqa: BLE001
            return _Skipped(f"function parse error: {e}")

    # Everything else: try sqlglot AST. CREATE TABLE is preprocessed first because
    # sqlglot's tsql dialect rejects column-level `PRIMARY KEY CLUSTERED` /
    # `UNIQUE NONCLUSTERED`; we strip the qualifier (capturing it separately).
    parse_input = batch
    clustered_by_column: dict[str, bool] = {}
    if head == "TABLE":
        parse_input, clustered_by_column = prepare_table_sql(batch)

    try:
        stmts = parse_statements(parse_input)
    except Exception as e:  # noqa: BLE001
        return _Skipped(f"sqlglot parse error: {e}")
    if not stmts:
        return _Skipped("empty parse result")

    node = stmts[0]
    kind = (getattr(node, "kind", "") or "").upper()

    try:
        if kind == "TABLE":
            return parse_table(node, clustered_by_column=clustered_by_column)
        if "INDEX" in kind:
            return parse_index(node)
        if kind == "TYPE":
            return parse_type(node)
        if kind == "SYNONYM":
            return parse_synonym(node)
        # exp.Command fallback (sqlglot doesn't structurally handle these):
        if isinstance(node, exp.Command):
            head_upper = head
            if head_upper == "TYPE":
                return parse_type(node)
            if head_upper == "SYNONYM":
                return parse_synonym(node)
            return _Skipped(f"unsupported Command kind: head={head_upper!r}")
    except Exception as e:  # noqa: BLE001
        return _Skipped(f"{kind} parse error: {e}")

    return _Skipped(f"unsupported AST kind: {kind!r}")


def _expand_view_stars(objects: list[Any]) -> None:
    """Replace ``tbl.*`` entries in each view's column list with that table's columns.

    Only resolves against tables in *this* parse set; aliases from FROM are
    matched by alias-name == table-name (the common case in the corpus). When
    a ``tbl.*`` cannot be resolved the literal is left in place for downstream
    tools to handle.
    """
    from tsql_util.schema import TableDescription, ViewColumn, ViewDescription

    tables_by_name: dict[str, TableDescription] = {}
    for obj in objects:
        if isinstance(obj, TableDescription):
            tables_by_name[obj.name.lower()] = obj

    for obj in objects:
        if not isinstance(obj, ViewDescription):
            continue
        if not any(c.name.endswith(".*") or c.name == "*" for c in obj.columns):
            continue
        expanded: list[ViewColumn] = []
        for c in obj.columns:
            if c.name.endswith(".*"):
                tbl = tables_by_name.get(c.name[:-2].lower())
                if tbl is not None:
                    expanded.extend(ViewColumn(name=col.name) for col in tbl.columns)
                    continue
            expanded.append(c)
        obj.columns = expanded


def _write_object(obj: Any, output: Path, *, parsed_at: str) -> None:
    """Dispatch an object to the right writer based on its dataclass type."""
    from tsql_util.schema import (
        AliasTypeDescription,
        FunctionDescription,
        IndexDescription,
        ProcedureDescription,
        SynonymDescription,
        TableDescription,
        TableTypeDescription,
        ViewDescription,
    )

    src = Path("(unknown source)")
    if isinstance(obj, TableDescription):
        writer.write_table(obj, output, source_path=src, parsed_at=parsed_at)
    elif isinstance(obj, ViewDescription):
        writer.write_view(obj, output, source_path=src, parsed_at=parsed_at)
    elif isinstance(obj, ProcedureDescription):
        writer.write_procedure(obj, output, source_path=src, parsed_at=parsed_at)
    elif isinstance(obj, FunctionDescription):
        writer.write_function(obj, output, source_path=src, parsed_at=parsed_at)
    elif isinstance(obj, IndexDescription):
        writer.write_index(obj, output, source_path=src, parsed_at=parsed_at)
    elif isinstance(obj, AliasTypeDescription):
        writer.write_alias_type(obj, output, source_path=src, parsed_at=parsed_at)
    elif isinstance(obj, TableTypeDescription):
        writer.write_table_type(obj, output, source_path=src, parsed_at=parsed_at)
    elif isinstance(obj, SynonymDescription):
        writer.write_synonym(obj, output, source_path=src, parsed_at=parsed_at)
