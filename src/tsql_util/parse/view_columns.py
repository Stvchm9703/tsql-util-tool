"""AST-based view-column resolution with structured provenance (design §4–§5).

Turns a view's SELECT list — including ``alias.*`` and bare ``SELECT *`` — into an
explicit, ordered list of :class:`ViewColumn`, each carrying best-effort provenance
(source schema / object / column / kind). Resolution maps ``FROM`` / ``JOIN``
aliases to real source objects (tables, views, synonyms) using the parsed AST,
follows synonyms to their base object, and expands view-of-view in dependency order.

Never crashes: any failure falls back to name-only columns (design §9).
"""

from __future__ import annotations

import contextlib
import warnings
from dataclasses import dataclass, field
from typing import Any

import sqlglot.expressions as exp

from tsql_util.parse.dependency import build_dependency_graph, topological_order
from tsql_util.parse.select_columns import extract_view_columns
from tsql_util.parse.sqlglot_facade import parse_statements
from tsql_util.schema import (
    SynonymDescription,
    TableDescription,
    ViewColumn,
    ViewDescription,
)

DEFAULT_SCHEMA = "dbo"


@dataclass
class _Entry:
    """A catalog entry for one resolvable source object."""

    schema: str
    name: str
    kind: str  # "table" | "view" | "synonym"
    columns: list[str] = field(default_factory=list)
    target_schema: str = ""  # for synonyms
    target_name: str = ""  # for synonyms


@dataclass
class Catalog:
    """Index of known objects by (schema, name) and by bare name (lowercased)."""

    by_qualified: dict[tuple[str, str], _Entry] = field(default_factory=dict)
    by_name: dict[str, list[_Entry]] = field(default_factory=dict)

    def add(self, entry: _Entry) -> None:
        key = (entry.schema.lower(), entry.name.lower())
        self.by_qualified[key] = entry
        self.by_name.setdefault(entry.name.lower(), []).append(entry)

    def lookup(self, schema: str | None, name: str) -> _Entry | None:
        """Resolve an object reference, preferring an exact (schema, name) match.

        Falls back to a bare-name match only when it is unambiguous (design §9
        cross-schema collision policy).
        """
        if schema:
            entry = self.by_qualified.get((schema.lower(), name.lower()))
            if entry is not None:
                return entry
        candidates = self.by_name.get(name.lower(), [])
        if len(candidates) == 1:
            return candidates[0]
        if schema:
            # Ambiguous bare name but a schema was given that didn't match exactly.
            return None
        return None


def build_catalog(objects: list[Any]) -> Catalog:
    """Index tables / views / synonyms by (schema, name) and bare name.

    View columns may be unresolved at first; they are filled in by ``expand_views``
    as each view is resolved in topological order.
    """
    catalog = Catalog()
    for obj in objects:
        if isinstance(obj, TableDescription):
            catalog.add(
                _Entry(
                    schema=obj.schema,
                    name=obj.name,
                    kind="table",
                    columns=[c.name for c in obj.columns],
                )
            )
        elif isinstance(obj, ViewDescription):
            catalog.add(
                _Entry(
                    schema=obj.schema,
                    name=obj.name,
                    kind="view",
                    columns=[c.name for c in obj.columns],
                )
            )
        elif isinstance(obj, SynonymDescription):
            catalog.add(
                _Entry(
                    schema=obj.schema,
                    name=obj.name,
                    kind="synonym",
                    target_schema=obj.target_schema,
                    target_name=obj.target_name,
                )
            )
    return catalog


@dataclass
class _Resolved:
    """A FROM/JOIN source resolved (best-effort) against the catalog."""

    schema: str
    object: str
    kind: str  # "table" | "view" | "synonym" | "" (unresolved)
    columns: list[str] = field(default_factory=list)


def _follow(entry: _Entry, catalog: Catalog, view_name: str) -> _Resolved:
    """Resolve a catalog entry to a base object, following synonyms transparently.

    A synonym whose base is not in the catalog stays a synonym (``kind="synonym"``)
    and triggers a warning (design §3 / §9).
    """
    seen: set[tuple[str, str]] = set()
    cur = entry
    while cur.kind == "synonym":
        key = (cur.schema.lower(), cur.name.lower())
        if key in seen:  # defensive: synonym cycle
            break
        seen.add(key)
        base = catalog.lookup(cur.target_schema, cur.target_name)
        if base is None:
            warnings.warn(
                f"view {view_name!r}: synonym {cur.schema}.{cur.name} -> "
                f"{cur.target_schema}.{cur.target_name} could not be back-traced to a "
                f"base object in the catalog; leaving provenance as the synonym.",
                stacklevel=2,
            )
            return _Resolved(schema=cur.schema, object=cur.name, kind="synonym")
        cur = base
    return _Resolved(schema=cur.schema, object=cur.name, kind=cur.kind, columns=list(cur.columns))


def _table_ref(node: exp.Table) -> tuple[str | None, str, str]:
    """Return (schema, name, alias) for a FROM/JOIN ``exp.Table`` node."""
    db = node.args.get("db")
    schema = db.name if db is not None and getattr(db, "name", "") else None
    name = node.name
    alias = node.alias or name
    return schema, name, alias


def _build_alias_map(select: exp.Select, catalog: Catalog, view_name: str) -> dict[str, _Resolved]:
    """Map each FROM/JOIN alias (lowercased) to its resolved source.

    Derived tables / TVF / APPLY / subqueries become unresolved entries.
    """
    alias_map: dict[str, _Resolved] = {}

    sources: list[Any] = []
    from_node = select.find(exp.From)
    if isinstance(from_node, exp.From):
        if from_node.this is not None:
            sources.append(from_node.this)
        sources.extend(from_node.expressions or [])
    for join in select.args.get("joins") or []:
        if isinstance(join, exp.Join):
            sources.append(join.this)

    for src in sources:
        if src is None:
            continue
        if isinstance(src, exp.Table):
            schema, name, alias = _table_ref(src)
            entry = catalog.lookup(schema, name)
            if entry is None:
                alias_map[alias.lower()] = _Resolved(schema=schema or "", object=name, kind="")
            else:
                alias_map[alias.lower()] = _follow(entry, catalog, view_name)
        else:
            # Derived table / subquery / TVF / APPLY — unresolved, name-only.
            alias = getattr(src, "alias", "") or ""
            if alias:
                alias_map[alias.lower()] = _Resolved(schema="", object="", kind="")
    return alias_map


def _single_source(alias_map: dict[str, _Resolved], select: exp.Select) -> _Resolved | None:
    """Return the sole resolvable source when there are no joins, else None."""
    if select.args.get("joins"):
        return None
    resolved = [r for r in alias_map.values() if r.kind in ("table", "view")]
    if len(resolved) == 1:
        return resolved[0]
    return None


def _expand_star_source(resolved: _Resolved) -> list[ViewColumn]:
    return [
        ViewColumn(
            name=col,
            source_schema=resolved.schema,
            source_object=resolved.object,
            source_column=col,
            source_kind=resolved.kind,
        )
        for col in resolved.columns
    ]


def _column_provenance(name: str, alias_map: dict[str, _Resolved], table: str | None) -> ViewColumn:
    """Build a ViewColumn for ``[alias.]name`` using the alias map."""
    if table:
        resolved = alias_map.get(table.lower())
        if resolved is not None and resolved.kind:
            return ViewColumn(
                name=name,
                source_schema=resolved.schema,
                source_object=resolved.object,
                source_column=name,
                source_kind=resolved.kind,
            )
    # Unqualified column with exactly one resolvable source → attribute to it.
    if not table:
        resolved_sources = [r for r in alias_map.values() if r.kind in ("table", "view")]
        if len(resolved_sources) == 1 and name in resolved_sources[0].columns:
            r = resolved_sources[0]
            return ViewColumn(
                name=name,
                source_schema=r.schema,
                source_object=r.object,
                source_column=name,
                source_kind=r.kind,
            )
    return ViewColumn(name=name)


def _resolve_expression(
    expr: exp.Expression,
    alias_map: dict[str, _Resolved],
    select: exp.Select,
    view_name: str,
) -> list[ViewColumn]:
    """Emit ViewColumn(s) for one select-list expression (design §4)."""
    # `alias.*`
    if isinstance(expr, exp.Column) and isinstance(expr.this, exp.Star):
        table = expr.args.get("table")
        alias = table.name if table is not None and getattr(table, "name", "") else ""
        if alias:
            resolved = alias_map.get(alias.lower())
            if resolved is not None and resolved.kind in ("table", "view") and resolved.columns:
                return _expand_star_source(resolved)
            if resolved is not None and resolved.kind == "synonym":
                warnings.warn(
                    f"view {view_name!r}: cannot expand {alias}.* — source is an "
                    f"un-back-traceable synonym; leaving a name-only sentinel.",
                    stacklevel=2,
                )
            return [ViewColumn(name=f"{alias}.*")]
        # bare `*` wrapped as Column(Star) — fall through to bare-star handling
        expr = exp.Star()

    # bare `*`
    if isinstance(expr, exp.Star):
        single = _single_source(alias_map, select)
        if single is not None and single.columns:
            return _expand_star_source(single)
        return [ViewColumn(name="*")]

    # `expr AS alias`
    if isinstance(expr, exp.Alias):
        inner = expr.this
        out_name = expr.alias
        if isinstance(inner, exp.Column) and not isinstance(inner.this, exp.Star):
            table = inner.args.get("table")
            tbl_name = table.name if table is not None and getattr(table, "name", "") else None
            col = _column_provenance(inner.name, alias_map, tbl_name)
            return [
                ViewColumn(
                    name=out_name,
                    source_schema=col.source_schema,
                    source_object=col.source_object,
                    source_column=col.source_column,
                    source_kind=col.source_kind,
                )
            ]
        # computed / expression / function call
        return [ViewColumn(name=out_name)]

    # bare column reference `[alias.]col`
    if isinstance(expr, exp.Column):
        table = expr.args.get("table")
        tbl_name = table.name if table is not None and getattr(table, "name", "") else None
        return [_column_provenance(expr.name, alias_map, tbl_name)]

    # anything else (function call, literal, etc.) with no alias → name-only if nameable
    name = getattr(expr, "alias_or_name", "") or ""
    return [ViewColumn(name=name)] if name else []


def resolve_view_columns(view: ViewDescription, catalog: Catalog) -> list[ViewColumn]:
    """Resolve a view's output columns with provenance (design §5).

    On any failure, falls back to the best-effort name extractor with empty
    provenance (design §9 — never crash).
    """
    try:
        stmts = parse_statements(view.body)
        select: exp.Select | None = None
        for stmt in stmts:
            if isinstance(stmt, exp.Create):
                candidate = stmt.args.get("expression")
                if isinstance(candidate, exp.Select):
                    select = candidate
                    break
        if select is None:
            raise ValueError("no SELECT found in view body")

        alias_map = _build_alias_map(select, catalog, view.qualified_name)
        out: list[ViewColumn] = []
        for expr in select.expressions:
            out.extend(_resolve_expression(expr, alias_map, select, view.qualified_name))
        if not out:
            raise ValueError("no columns resolved")
        return out
    except Exception:  # noqa: BLE001 — body-preserving fallback (design §9)
        return [ViewColumn(name=c) for c in extract_view_columns(view.body)]


def expand_views(objects: list[Any]) -> None:
    """Resolve every view's columns in dependency order, in place (design §5/§6).

    Views are processed deps-first (via the dependency graph) so a later view can
    expand ``earlierview.*`` against the already-resolved earlier view. Cyclic
    views are processed best-effort with whatever catalog is available.
    """
    views = [o for o in objects if isinstance(o, ViewDescription)]
    if not views:
        return

    catalog = build_catalog(objects)
    views_by_qn = {v.qualified_name: v for v in views}

    # Topological order (deps before dependents); fall back to input order on cycles.
    ordered_qns: list[str] = []
    with contextlib.suppress(Exception):
        g = build_dependency_graph(objects)
        ordered_qns = topological_order(g)

    ordered_views: list[ViewDescription] = []
    seen: set[str] = set()
    for qn in ordered_qns:
        v = views_by_qn.get(qn)
        if v is not None and qn not in seen:
            ordered_views.append(v)
            seen.add(qn)
    for v in views:  # append any view not covered by topo order (cycles/missing)
        if v.qualified_name not in seen:
            ordered_views.append(v)
            seen.add(v.qualified_name)

    for view in ordered_views:
        resolved = resolve_view_columns(view, catalog)
        view.columns = resolved
        # Feed the resolved columns back so later views can expand `thisview.*`.
        entry = catalog.by_qualified.get((view.schema.lower(), view.name.lower()))
        if entry is not None:
            entry.columns = [c.name for c in resolved]
