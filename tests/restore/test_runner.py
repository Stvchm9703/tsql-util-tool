"""Integration tests for restore/runner.py — requires a live MS SQL instance."""

import pytest


@pytest.mark.integration
def test_restore_from_directory(tmp_path):
    from tsql_util.backup.connector import connect
    from tsql_util.restore.runner import restore_from_directory

    with connect() as conn:
        result = restore_from_directory(tmp_path, conn)
    assert isinstance(result.created, list)
    assert isinstance(result.failed, list)
