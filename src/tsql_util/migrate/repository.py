"""Pure migration repository: discovery and status computation."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from tsql_util.migrate import layout
from tsql_util.migrate.migration import Migration, parse_migration_file


@dataclass(frozen=True)
class AppliedRow:
    version: str
    name: str
    applied_at: str
    checksum: str


@dataclass
class StatusRow:
    version: str
    name: str
    state: str  # "applied" | "pending" | "drifted" | "missing"
    applied_at: str = field(default="")


def discover_migrations(migrations_dir: Path) -> list[Migration]:
    """Discover and return all valid migration files sorted by version."""
    result: list[Migration] = []
    for path in sorted(migrations_dir.glob("*.sql")):
        if layout.parse_filename(path.name) is None:
            continue
        result.append(parse_migration_file(path))
    return result


def compute_status(
    migrations: list[Migration],
    applied: dict[str, AppliedRow],
) -> list[StatusRow]:
    """Compute the status of all migrations, including missing ones."""
    rows: list[StatusRow] = []
    seen_versions: set[str] = set()

    for m in migrations:
        seen_versions.add(m.version)
        if m.version not in applied:
            rows.append(StatusRow(version=m.version, name=m.name, state="pending"))
        elif applied[m.version].checksum != m.checksum:
            rows.append(
                StatusRow(
                    version=m.version,
                    name=m.name,
                    state="drifted",
                    applied_at=applied[m.version].applied_at,
                )
            )
        else:
            rows.append(
                StatusRow(
                    version=m.version,
                    name=m.name,
                    state="applied",
                    applied_at=applied[m.version].applied_at,
                )
            )

    # Applied versions with no on-disk file → "missing"
    for version, row in applied.items():
        if version not in seen_versions:
            rows.append(StatusRow(version=version, name=row.name, state="missing"))

    rows.sort(key=lambda r: r.version)
    return rows


def pending(
    migrations: list[Migration],
    applied: dict[str, AppliedRow],
) -> list[Migration]:
    """Return migrations whose version is not in applied."""
    return [m for m in migrations if m.version not in applied]


def has_pending_or_drift(rows: list[StatusRow]) -> bool:
    """Return True if any row has state pending, drifted, or missing."""
    return any(r.state in {"pending", "drifted", "missing"} for r in rows)
