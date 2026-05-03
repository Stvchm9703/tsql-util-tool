"""Dependency graph + topological ordering for description objects."""

from __future__ import annotations

from typing import Any

import networkx as nx


class DependencyCycleError(RuntimeError):
    """Raised when the dependency graph contains a cycle."""


def build_dependency_graph(objects: list[Any]) -> nx.DiGraph:
    """Build a directed graph: edges point from dependency to dependent."""
    g: nx.DiGraph = nx.DiGraph()
    for obj in objects:
        qn = _qualified_name(obj)
        g.add_node(qn, obj=obj)
    for obj in objects:
        qn = _qualified_name(obj)
        for ref in getattr(obj, "dependencies_references", []) or []:
            if ref == qn:
                continue
            if ref not in g:
                g.add_node(ref, obj=None)
            g.add_edge(ref, qn)
    return g


def topological_order(g: nx.DiGraph) -> list[str]:
    """Return qualified names in dependency order (deps before dependents).

    Raises `DependencyCycleError` if the graph has a cycle.
    """
    if not nx.is_directed_acyclic_graph(g):
        cycles = list(nx.simple_cycles(g))[:3]
        raise DependencyCycleError(f"dependency cycles detected: {cycles}")
    return list(nx.topological_sort(g))


def _qualified_name(obj: Any) -> str:
    if hasattr(obj, "qualified_name"):
        return obj.qualified_name
    return f"{obj.schema}.{obj.name}"
