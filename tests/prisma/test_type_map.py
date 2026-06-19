"""Tests for the T-SQL -> Prisma type mapping (spec §6)."""

import pytest

from tsql_util.prisma.type_map import is_known, map_type


@pytest.mark.parametrize(
    ("tsql", "expected"),
    [
        ("int", ("Int", None)),
        ("INT", ("Int", None)),
        ("int identity", ("Int", None)),
        # sqlglot canonicalizes `int` -> `INTEGER`; the parser emits that spelling.
        ("INTEGER", ("Int", None)),
        ("integer", ("Int", None)),
        ("bigint", ("BigInt", None)),
        ("smallint", ("Int", "@db.SmallInt")),
        ("tinyint", ("Int", "@db.TinyInt")),
        ("bit", ("Boolean", None)),
        ("money", ("Decimal", "@db.Money")),
        ("smallmoney", ("Decimal", "@db.SmallMoney")),
        ("float", ("Float", None)),
        ("real", ("Float", "@db.Real")),
        ("text", ("String", "@db.Text")),
        ("ntext", ("String", "@db.NText")),
        ("date", ("DateTime", "@db.Date")),
        ("datetime", ("DateTime", "@db.DateTime")),
        ("datetime2", ("DateTime", "@db.DateTime2")),
        ("smalldatetime", ("DateTime", "@db.SmallDateTime")),
        ("time", ("DateTime", "@db.Time")),
        ("datetimeoffset", ("DateTime", "@db.DateTimeOffset")),
        ("uniqueidentifier", ("String", "@db.UniqueIdentifier")),
        ("image", ("Bytes", "@db.Image")),
        ("xml", ("String", "@db.Xml")),
        ("timestamp", ("Bytes", "@db.Timestamp")),
        ("rowversion", ("Bytes", "@db.Timestamp")),
    ],
)
def test_simple_mappings(tsql, expected):
    assert map_type(tsql) == expected


@pytest.mark.parametrize(
    ("tsql", "expected"),
    [
        ("decimal(18,4)", ("Decimal", "@db.Decimal(18,4)")),
        ("numeric(10,0)", ("Decimal", "@db.Decimal(10,0)")),
        ("decimal(10, 2)", ("Decimal", "@db.Decimal(10,2)")),  # whitespace collapsed
        ("char(10)", ("String", "@db.Char(10)")),
        ("nchar(5)", ("String", "@db.NChar(5)")),
        ("varchar(255)", ("String", "@db.VarChar(255)")),
        ("nvarchar(255)", ("String", "@db.NVarChar(255)")),
        ("binary(16)", ("Bytes", "@db.Binary(16)")),
        ("varbinary(64)", ("Bytes", "@db.VarBinary(64)")),
    ],
)
def test_argument_passthrough(tsql, expected):
    assert map_type(tsql) == expected


@pytest.mark.parametrize(
    ("tsql", "expected"),
    [
        ("varchar(max)", ("String", "@db.VarChar(Max)")),
        ("nvarchar(MAX)", ("String", "@db.NVarChar(Max)")),
        ("varbinary(max)", ("Bytes", "@db.VarBinary(Max)")),
    ],
)
def test_max_is_capitalized(tsql, expected):
    assert map_type(tsql) == expected


def test_unknown_type_falls_back_to_string():
    assert map_type("geography") == ("String", None)
    assert is_known("geography") is False


def test_is_known_true_for_mapped_types():
    assert is_known("nvarchar(50)") is True
    assert is_known("int") is True
    assert is_known("DATETIME2") is True
