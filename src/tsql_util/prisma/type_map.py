"""T-SQL -> Prisma type mapping for the ``sqlserver`` connector.

``map_type`` lowercases the base type (reusing the ``_base_type`` precedent from
``generate/renderer.py``), preserves precision/length arguments for the native
attribute, and emits Prisma's capital ``Max`` for ``(max)`` length specifiers.
"""

from __future__ import annotations

import re

# Base types whose Prisma scalar requires NO native attribute.
# Note: the parser canonicalizes T-SQL types via sqlglot, so ``int`` arrives as
# ``INTEGER`` — both spellings are mapped here so generation works on real parsed data.
_SCALAR_ONLY: dict[str, str] = {
    "int": "Int",
    "integer": "Int",
    "bigint": "BigInt",
    "bit": "Boolean",
    "float": "Float",
}

# Base types mapping to (scalar, fixed native attr) with no argument.
_FIXED_NATIVE: dict[str, tuple[str, str]] = {
    "smallint": ("Int", "@db.SmallInt"),
    "tinyint": ("Int", "@db.TinyInt"),
    "money": ("Decimal", "@db.Money"),
    "smallmoney": ("Decimal", "@db.SmallMoney"),
    "real": ("Float", "@db.Real"),
    "text": ("String", "@db.Text"),
    "ntext": ("String", "@db.NText"),
    "date": ("DateTime", "@db.Date"),
    "datetime": ("DateTime", "@db.DateTime"),
    "datetime2": ("DateTime", "@db.DateTime2"),
    "smalldatetime": ("DateTime", "@db.SmallDateTime"),
    "time": ("DateTime", "@db.Time"),
    "datetimeoffset": ("DateTime", "@db.DateTimeOffset"),
    "uniqueidentifier": ("String", "@db.UniqueIdentifier"),
    "image": ("Bytes", "@db.Image"),
    "xml": ("String", "@db.Xml"),
    "timestamp": ("Bytes", "@db.Timestamp"),
    "rowversion": ("Bytes", "@db.Timestamp"),
}

# Base types that carry argument(s): (scalar, native attr keyword).
# The argument list, if present, is passed through verbatim (with Max capitalized).
_ARG_NATIVE: dict[str, tuple[str, str]] = {
    "decimal": ("Decimal", "@db.Decimal"),
    "numeric": ("Decimal", "@db.Decimal"),
    "char": ("String", "@db.Char"),
    "nchar": ("String", "@db.NChar"),
    "varchar": ("String", "@db.VarChar"),
    "nvarchar": ("String", "@db.NVarChar"),
    "binary": ("Bytes", "@db.Binary"),
    "varbinary": ("Bytes", "@db.VarBinary"),
}

_ALL_KNOWN = set(_SCALAR_ONLY) | set(_FIXED_NATIVE) | set(_ARG_NATIVE)


def _base_type(t: str) -> str:
    return re.split(r"[\s(]", t.strip())[0].lower()


def _args(t: str) -> str | None:
    """Return the inner argument string of a ``base(...)`` type, else None.

    ``decimal(10,2)`` -> ``"10,2"``; ``nvarchar(max)`` -> ``"Max"`` (capitalized);
    whitespace inside args is collapsed.
    """
    m = re.search(r"\(([^)]*)\)", t)
    if not m:
        return None
    raw = m.group(1).strip()
    parts = [p.strip() for p in raw.split(",")]
    parts = ["Max" if p.lower() == "max" else p for p in parts]
    return ",".join(parts)


def is_known(data_type: str) -> bool:
    """True when the base type has an explicit Prisma mapping (not the fallback)."""
    return _base_type(data_type) in _ALL_KNOWN


def map_type(data_type: str) -> tuple[str, str | None]:
    """Return ``(prisma_scalar, native_attr_or_None)`` for a T-SQL type string."""
    base = _base_type(data_type)

    if base in _SCALAR_ONLY:
        return _SCALAR_ONLY[base], None

    if base in _FIXED_NATIVE:
        return _FIXED_NATIVE[base]

    if base in _ARG_NATIVE:
        scalar, keyword = _ARG_NATIVE[base]
        args = _args(data_type)
        native = f"{keyword}({args})" if args is not None else keyword
        return scalar, native

    # Unknown base type — fall back to String, no native attr.
    return "String", None
