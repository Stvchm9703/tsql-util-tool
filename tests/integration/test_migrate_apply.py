"""Integration test: full migrate lifecycle against a real MS SQL database.

Marked with ``@pytest.mark.integration`` and excluded from the default test
gate (``-m 'not integration'``).  To run manually::

    uv run pytest tests/integration/test_migrate_apply.py -m integration --no-cov -v

The test requires a live SQL Server accessible via the variables in ``.env``
(``MSSQL_SERVER``, ``MSSQL_DATABASE``, ``MSSQL_USER``, ``MSSQL_PASSWORD``,
``MSSQL_DRIVER``).  Collection never requires a live server — all DB access is
inside the test body, which is skipped at runtime if the connection fails.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _can_connect() -> bool:
    """Return True only if the DB vars are set AND a connection succeeds."""
    required = ("MSSQL_SERVER", "MSSQL_DATABASE", "MSSQL_USER", "MSSQL_PASSWORD")
    if not all(os.environ.get(k) for k in required):
        return False
    try:
        from tsql_util.backup.connector import connect
        with connect() as conn:
            conn.cursor().execute("SELECT 1")
        return True
    except Exception:
        return False


_DB_AVAILABLE = _can_connect()


# ---------------------------------------------------------------------------
# Integration test
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.skipif(not _DB_AVAILABLE, reason="No live DB connection available")
def test_migrate_full_lifecycle(tmp_path: Path) -> None:
    """init → new → up → status → rollback → load"""
    from tsql_util.backup.connector import connect
    from tsql_util.migrate import config as mcfg
    from tsql_util.migrate import layout as mlayout
    from tsql_util.migrate import repository, runner, tracker
    from tsql_util.migrate.initializer import init_project

    project = tmp_path / "db"

    # -- init --
    init_project(project)
    assert mlayout.config_path(project).exists()
    assert (project / "migrations").is_dir()

    cfg = mcfg.read_config(project)
    mig_dir = mcfg.resolved_migrations_dir(project, cfg)

    # -- new --
    from tsql_util.migrate import layout as lay

    version = lay.make_version()
    filename = lay.make_filename(version, "integration_test")
    dest = mig_dir / filename
    dest.write_text(
        (
            "-- migrate:up\n"
            "CREATE TABLE dbo.__migrate_test_t4 (id INT PRIMARY KEY);\n"
            "\n"
            "-- migrate:down\n"
            "DROP TABLE dbo.__migrate_test_t4;\n"
        ),
        encoding="utf-8",
    )

    migrations = repository.discover_migrations(mig_dir)
    assert len(migrations) == 1

    with connect() as conn:
        # -- ensure table --
        tracker.ensure_table(conn, cfg)

        # -- up --
        applied = tracker.applied_versions(conn, cfg)
        pend = repository.pending(migrations, applied)
        assert len(pend) == 1

        up_result = runner.run_up(conn, cfg, pend)
        assert not up_result.failed, up_result.steps

        # -- status --
        applied_after_up = tracker.applied_versions(conn, cfg)
        rows = repository.compute_status(migrations, applied_after_up)
        assert all(r.state == "applied" for r in rows), rows
        assert not repository.has_pending_or_drift(rows)

        # -- rollback --
        applied_migs = [
            {m.version: m for m in migrations}[v]
            for v in sorted(applied_after_up)
            if v in {m.version for m in migrations}
        ]
        down_result = runner.run_rollback(conn, cfg, applied_migs, steps=1)
        assert not down_result.failed, down_result.steps

        applied_after_rollback = tracker.applied_versions(conn, cfg)
        assert not applied_after_rollback

        # -- load (schema is empty; just baseline) --
        schema_path = mcfg.resolved_schema_file(project, cfg)
        schema_path.write_text("-- empty schema\n", encoding="utf-8")

        load_result = runner.load_schema(
            conn, cfg, schema_path.read_text(encoding="utf-8"), migrations
        )
        assert not load_result.failed, load_result.steps

        # All migrations should now be baselined in the tracking table
        final_applied = tracker.applied_versions(conn, cfg)
        assert version in final_applied

        # Cleanup: remove the baseline rows and the test table if it got created
        try:
            conn.cursor().execute("DROP TABLE IF EXISTS dbo.__migrate_test_t4")
            conn.commit()
        except Exception:
            conn.rollback()

        # Remove tracking rows for this run
        cur = conn.cursor()
        qualified = f"[{cfg.tracking_schema}].[{cfg.tracking_table}]"
        cur.execute(f"DELETE FROM {qualified} WHERE version = ?", version)
        conn.commit()
