"""Diff for CREATE TYPE / DROP TYPE (alias types and TVP table types)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from tsql_util.schema import AliasTypeDescription, TableTypeDescription


@dataclass
class TypeAdded:
    obj: Any


@dataclass
class TypeDropped:
    obj: Any


@dataclass
class TypeReplaced:
    before: Any
    after: Any


@dataclass
class DependentRoutine:
    """A procedure/function that references a swapped type, in its source and/or target form.

    ``source`` is the routine as it exists today (pre-migration); ``target`` is the
    routine as it should exist after migration (``None`` when the routine itself is
    unchanged and only present in one snapshot).
    """

    source: Any | None
    target: Any | None

    @property
    def qualified_name(self) -> str:
        obj = self.target if self.target is not None else self.source
        return obj.qualified_name


@dataclass
class TypeSwap:
    """A ``TypeReplaced`` whose type has dependent routines — requires a 5-step swap."""

    before: Any
    after: Any
    dependents: list[DependentRoutine]


TypeChange = TypeAdded | TypeDropped | TypeReplaced | TypeSwap


def _type_changed(before: Any, after: Any) -> bool:
    """True when *before* and *after* (same qualified_name) differ structurally.

    Alias types compare by ``(base_type, nullable)``; table types compare by
    their column list. A change of kind (alias <-> table) always counts as
    changed.
    """
    if isinstance(before, AliasTypeDescription) and isinstance(after, AliasTypeDescription):
        return (before.base_type, before.nullable) != (after.base_type, after.nullable)
    if isinstance(before, TableTypeDescription) and isinstance(after, TableTypeDescription):
        return before.columns != after.columns
    return True


def diff_types(a: list, b: list) -> list[TypeChange]:
    """Diff two lists of alias/table type descriptions, keyed by qualified_name."""
    changes: list[TypeChange] = []

    a_map = {t.qualified_name: t for t in a}
    b_map = {t.qualified_name: t for t in b}

    for qn, before in a_map.items():
        after = b_map.get(qn)
        if after is None:
            changes.append(TypeDropped(obj=before))
        elif _type_changed(before, after):
            changes.append(TypeReplaced(before=before, after=after))

    for qn, after in b_map.items():
        if qn not in a_map:
            changes.append(TypeAdded(obj=after))

    return changes
