"""pyodbc connection factory — reads credentials from environment variables."""

from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Generator

import pyodbc


def _build_connection_string() -> str:
    server = os.environ.get("MSSQL_SERVER", "localhost")
    database = os.environ.get("MSSQL_DATABASE", "master")
    user = os.environ.get("MSSQL_USER", "sa")
    password = os.environ.get("MSSQL_PASSWORD", "")
    driver = os.environ.get("MSSQL_DRIVER", "ODBC Driver 17 for SQL Server")
    return (
        f"DRIVER={{{driver}}};"
        f"SERVER={server};"
        f"DATABASE={database};"
        f"UID={user};"
        f"PWD={password};"
        f"TrustServerCertificate=yes;"
    )


@contextmanager
def connect() -> Generator[pyodbc.Connection, None, None]:
    """Yield an open pyodbc Connection; close on exit."""
    conn = pyodbc.connect(_build_connection_string(), autocommit=False)
    try:
        yield conn
    finally:
        conn.close()
