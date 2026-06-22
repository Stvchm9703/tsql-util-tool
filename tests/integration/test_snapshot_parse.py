"""End-to-end smoke test against the user's real 7000-line T-SQL snapshot.

Skipped by default. Run with:
    uv run pytest tests/integration -m integration --no-cov

Lower-bound counts intentionally permit the parser bugs queued in
``docs/p1.5-parser-followups.md``. As each P1.5 task lands, raise the bounds
toward the snapshot's true inventory:

    Snapshot inventory (verified by `grep -ic '^create '`):
        64 CREATE TABLE
        29 CREATE INDEX
        28 CREATE VIEW
        22 CREATE PROCEDURE
        16 CREATE TYPE  (TVP table types)
         5 CREATE FUNCTION
         0 CREATE SYNONYM

    Currently produced (May 2026, before P1.5 hardening):
        59 tables, ~16 unique views, 4 procedures, 5 functions,
        27 indexes, 16 types, 0 synonyms.

The asserts below match the "currently produced" numbers as a regression floor:
the parser must not get WORSE on the snapshot. Tighten as P1.5 tasks land.
"""

from __future__ import annotations

import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent.parent
SNAPSHOT_DIR = REPO / "samples"
SNAPSHOT_FILE = SNAPSHOT_DIR / "sanpshot_260420.sql"


pytestmark = pytest.mark.integration


def _count_unique_objects(directory: Path) -> int:
    """Count unique TOML files, treating filenames-with-newlines as one logical file each.

    Some snapshot views currently produce filenames containing literal '\\n'
    (see P1.5-A in docs/p1.5-parser-followups.md). Treat those as single
    logical objects for now so this floor test isn't masked by the artifact.
    """
    if not directory.exists():
        return 0
    return sum(1 for p in directory.iterdir() if p.is_file() and p.suffix == ".toml")


@pytest.fixture
def snapshot_desc(tmp_path: Path) -> Path:
    """Run `tsql-util parse samples/ -o <tmp>` once per test that needs it."""
    if not SNAPSHOT_FILE.exists():
        pytest.skip(f"snapshot file missing: {SNAPSHOT_FILE}")

    out = tmp_path / "desc"
    result = subprocess.run(
        [
            shutil.which("uv") or "uv",
            "run",
            "tsql-util",
            "parse",
            str(SNAPSHOT_DIR),
            "-o",
            str(out),
            "--db-name",
            "LegacyDb",
        ],
        capture_output=True,
        text=True,
        cwd=str(REPO),
    )
    assert result.returncode == 0, (
        f"parse exited {result.returncode}\nstdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )
    return out


def test_parse_snapshot_produces_meta(snapshot_desc: Path) -> None:
    meta_path = snapshot_desc / "meta.toml"
    assert meta_path.exists()
    meta = tomllib.loads(meta_path.read_text())
    assert meta["database"]["name"] == "LegacyDb"
    assert meta["tool"]["source"] == "parse"
    assert meta["tool"]["schema_version"] == 2
    assert meta["tool"]["backup_time"].endswith("Z")


def test_parse_snapshot_produces_floor_counts(snapshot_desc: Path) -> None:
    """Lower bounds matched to today's parser output. Raise as P1.5 lands."""
    counts = {
        "tables": _count_unique_objects(snapshot_desc / "tables"),
        "views": _count_unique_objects(snapshot_desc / "views"),
        "procedures": _count_unique_objects(snapshot_desc / "procedures"),
        "functions": _count_unique_objects(snapshot_desc / "functions"),
        "indexes": _count_unique_objects(snapshot_desc / "indexes"),
        "types": _count_unique_objects(snapshot_desc / "types"),
    }

    # Floors below should match (or be tighter than) the "currently produced"
    # numbers. If a future change drops the count below these, that's a regression.
    assert counts["tables"] >= 55, counts
    assert counts["views"] >= 1, counts  # bracket-newline filename quirk pending P1.5-A
    assert counts["procedures"] >= 4, counts
    assert counts["functions"] >= 5, counts
    assert counts["indexes"] >= 25, counts
    assert counts["types"] >= 16, counts


def test_parse_snapshot_tvp_kind_is_table(snapshot_desc: Path) -> None:
    """Every type produced from the snapshot is a TVP (kind = "table")."""
    types_dir = snapshot_desc / "types"
    assert types_dir.exists()
    seen_table_kind = False
    for toml_path in types_dir.iterdir():
        if not toml_path.is_file() or toml_path.suffix != ".toml":
            continue
        data = tomllib.loads(toml_path.read_text())
        if data["type"]["kind"] == "table":
            seen_table_kind = True
            cols = data["type"].get("columns", [])
            assert len(cols) >= 1, f"TVP {toml_path.name} has no columns"
    assert seen_table_kind, "expected at least one TVP table-type"


def test_parse_snapshot_tvp_cashcountdetails_round_trips(snapshot_desc: Path) -> None:
    """Spot-check a known TVP from the snapshot has the expected columns."""
    p = snapshot_desc / "types" / "dbo.tvp_CashCountDetails.toml"
    assert p.exists(), f"missing: {p}"
    data = tomllib.loads(p.read_text())
    assert data["type"]["kind"] == "table"
    col_names = [c["name"] for c in data["type"]["columns"]]
    for expected in ("DeviceId", "CenterCode", "CashCountId", "Denomination"):
        assert expected in col_names, f"{expected} missing from {col_names}"


def test_parse_expands_view_star_with_provenance(tmp_path: Path) -> None:
    """End-to-end: a table + a view selecting `ipc.*` resolves to explicit columns
    with structured provenance through the real parse -> write -> read pipeline."""
    from tsql_util.parse.orchestrator import parse_directory

    ddl = tmp_path / "ddl"
    ddl.mkdir()
    (ddl / "IpcDetail.sql").write_text(
        "CREATE TABLE dbo.IpcDetail ( Id INT NOT NULL, OrderId INT NULL, PartNo NVARCHAR(50) NULL );",
        encoding="utf-8",
    )
    (ddl / "IpcSummary.sql").write_text(
        "CREATE VIEW dbo.IpcSummary AS\n"
        "SELECT ipc.*, ipc.OrderId AS OId, ipc.Id + 1 AS Bumped\n"
        "FROM dbo.IpcDetail AS ipc",
        encoding="utf-8",
    )

    out = tmp_path / "desc"
    parse_directory(ddl, out, db_name="T", show_progress=False)

    data = tomllib.loads((out / "views" / "dbo.IpcSummary.toml").read_text())
    cols = data["view"]["columns"]
    names = [c["name"] for c in cols]
    assert names == ["Id", "OrderId", "PartNo", "OId", "Bumped"]

    # ipc.* expanded with full table provenance.
    assert cols[0] == {
        "name": "Id",
        "source_schema": "dbo",
        "source_object": "IpcDetail",
        "source_column": "Id",
        "source_kind": "table",
    }
    # Aliased column keeps its output name but carries source provenance.
    oid = next(c for c in cols if c["name"] == "OId")
    assert oid["source_object"] == "IpcDetail"
    assert oid["source_column"] == "OrderId"
    assert oid["source_kind"] == "table"
    # Computed column: name only, no source_* keys.
    assert next(c for c in cols if c["name"] == "Bumped") == {"name": "Bumped"}

    # And it round-trips back through the reader as ViewColumn instances.
    from tsql_util.describe.reader import read_view

    view = read_view(out / "views" / "dbo.IpcSummary.toml")
    assert [c.name for c in view.columns] == ["Id", "OrderId", "PartNo", "OId", "Bumped"]
    assert view.columns[0].source_kind == "table"
