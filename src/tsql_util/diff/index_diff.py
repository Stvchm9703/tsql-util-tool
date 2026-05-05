"""Drop+recreate diff for IndexDescription pairs."""

from __future__ import annotations

from dataclasses import dataclass

from tsql_util.schema import IndexDescription


@dataclass
class IndexAdded:
    index: IndexDescription


@dataclass
class IndexDropped:
    index: IndexDescription


@dataclass
class IndexReplaced:
    before: IndexDescription
    after: IndexDescription


IndexChange = IndexAdded | IndexDropped | IndexReplaced


def diff_indexes(
    a: dict[str, IndexDescription],
    b: dict[str, IndexDescription],
) -> list[IndexChange]:
    """Return changes between two index snapshots. Any structural change = drop+recreate."""
    changes: list[IndexChange] = []

    for qn, idx in a.items():
        if qn not in b:
            changes.append(IndexDropped(index=idx))
        elif idx != b[qn]:
            changes.append(IndexReplaced(before=idx, after=b[qn]))

    for qn, idx in b.items():
        if qn not in a:
            changes.append(IndexAdded(index=idx))

    return changes
