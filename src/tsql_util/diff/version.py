"""Schema version checking utilities for description sets."""

from __future__ import annotations

from dataclasses import dataclass

from tsql_util.diff.loader import DescriptionSet


@dataclass
class VersionReport:
    """Result of comparing schema versions across two description sets."""

    current: int
    """The tool's own current schema version."""

    source: int | None
    """Schema version recorded in the source description set (None = unknown)."""

    target: int | None
    """Schema version recorded in the target description set (None = unknown)."""

    @property
    def versions_match(self) -> bool:
        """True only when both source and target are known and equal."""
        return self.source is not None and self.target is not None and self.source == self.target

    @property
    def source_drifts(self) -> bool:
        """True when source version is known but differs from the current tool version."""
        return self.source is not None and self.source != self.current

    @property
    def target_drifts(self) -> bool:
        """True when target version is known but differs from the current tool version."""
        return self.target is not None and self.target != self.current

    @property
    def source_unknown(self) -> bool:
        """True when the source version could not be determined."""
        return self.source is None

    @property
    def target_unknown(self) -> bool:
        """True when the target version could not be determined."""
        return self.target is None

    @property
    def has_drift(self) -> bool:
        """True when any version is unknown or drifts from current."""
        return (
            self.source_unknown
            or self.target_unknown
            or self.source_drifts
            or self.target_drifts
        )


def extract_schema_version(ds: DescriptionSet) -> int | None:
    """Extract the schema_version from a DescriptionSet, or None if unavailable."""
    if ds.meta is None:
        return None
    if ds.meta.tool is None:
        return None
    return ds.meta.tool.schema_version


def check_versions(
    *,
    current: int,
    source: int | None,
    target: int | None,
) -> VersionReport:
    """Compare schema versions and return a VersionReport.

    This is a pure function with no I/O side effects.

    Args:
        current: The tool's own current schema version.
        source: Schema version from the source description set (None = unknown).
        target: Schema version from the target description set (None = unknown).

    Returns:
        A VersionReport describing the relationship between all three versions.
    """
    return VersionReport(current=current, source=source, target=target)
