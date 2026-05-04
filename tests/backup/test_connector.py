"""Integration tests for connector.py — requires a live MS SQL instance."""

import pytest


@pytest.mark.integration
def test_connect_returns_connection():
    from tsql_util.backup.connector import connect

    with connect() as conn:
        cur = conn.cursor()
        cur.execute("SELECT 1")
        assert cur.fetchone()[0] == 1
