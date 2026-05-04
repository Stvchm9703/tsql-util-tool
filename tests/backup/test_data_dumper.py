"""Unit tests for data_dumper.py using a mock cursor."""

from pathlib import Path
from unittest.mock import MagicMock, patch

from tsql_util.backup.data_dumper import NULL_SENTINEL, _encode_value, dump_table


def _make_conn(rows: list[tuple], col_names: list[str], count: int) -> MagicMock:
    cursor = MagicMock()
    cursor.description = [(name,) for name in col_names]
    cursor.__iter__ = lambda self: iter(rows)

    def execute_side_effect(sql, *args):
        pass

    cursor.execute = MagicMock(side_effect=execute_side_effect)
    cursor.fetchone = MagicMock(return_value=(count,))

    conn = MagicMock()
    conn.cursor.return_value = cursor
    return conn


def test_encode_none_is_sentinel():
    assert _encode_value(None) == NULL_SENTINEL


def test_encode_bytes_is_base64():
    result = _encode_value(b"\x00\xff")
    assert result == "AP8="


def test_encode_string_passthrough():
    assert _encode_value("hello") == "hello"


def test_dump_table_writes_csv(tmp_path: Path):
    conn = _make_conn(
        rows=[(1, "alice@example.com"), (2, None)],
        col_names=["Id", "Email"],
        count=2,
    )
    out = dump_table(conn, "dbo", "Users", tmp_path)
    assert out.exists()
    lines = out.read_text().splitlines()
    assert lines[0] == "Id,Email"
    assert "alice@example.com" in lines[1]
    assert NULL_SENTINEL in lines[2]
