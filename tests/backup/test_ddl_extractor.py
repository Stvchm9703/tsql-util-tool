"""Integration tests for ddl_extractor.py — requires a live MS SQL instance."""

import pytest


@pytest.mark.integration
def test_extract_tables_returns_list():
    from tsql_util.backup.connector import connect
    from tsql_util.backup.ddl_extractor import extract_tables

    with connect() as conn:
        tables = extract_tables(conn)
    assert isinstance(tables, list)


@pytest.mark.integration
def test_extract_views_returns_list():
    from tsql_util.backup.connector import connect
    from tsql_util.backup.ddl_extractor import extract_views

    with connect() as conn:
        views = extract_views(conn)
    assert isinstance(views, list)
