"""Whole-replace diff for body-preserving objects (views, procedures, functions, synonyms)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


def _normalize(body: str) -> str:
    return re.sub(r"\s+", " ", body.strip()).upper()


@dataclass
class ObjectAdded:
    obj: Any


@dataclass
class ObjectDropped:
    obj: Any


@dataclass
class ObjectReplaced:
    before: Any
    after: Any


ObjectChange = ObjectAdded | ObjectDropped | ObjectReplaced


def diff_objects(
    a: dict[str, Any],
    b: dict[str, Any],
) -> list[ObjectChange]:
    """Diff two dicts of body-preserving objects keyed by qualified_name."""
    changes: list[ObjectChange] = []

    for qn, obj in a.items():
        if qn not in b:
            changes.append(ObjectDropped(obj=obj))
        elif _normalize(obj.body) != _normalize(b[qn].body):
            changes.append(ObjectReplaced(before=obj, after=b[qn]))

    for qn, obj in b.items():
        if qn not in a:
            changes.append(ObjectAdded(obj=obj))

    return changes
