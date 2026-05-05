"""Jinja2 renderer: renders .j2 template files using a DescriptionSet context."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined

# ── Type-mapping filters ──────────────────────────────────────────────────────

_TSQL_TO_CSHARP: dict[str, str] = {
    "int": "int",
    "bigint": "long",
    "smallint": "short",
    "tinyint": "byte",
    "bit": "bool",
    "float": "double",
    "real": "float",
    "decimal": "decimal",
    "numeric": "decimal",
    "money": "decimal",
    "smallmoney": "decimal",
    "char": "string",
    "varchar": "string",
    "nchar": "string",
    "nvarchar": "string",
    "text": "string",
    "ntext": "string",
    "datetime": "DateTime",
    "datetime2": "DateTime",
    "date": "DateOnly",
    "time": "TimeOnly",
    "datetimeoffset": "DateTimeOffset",
    "uniqueidentifier": "Guid",
    "varbinary": "byte[]",
    "binary": "byte[]",
    "image": "byte[]",
    "xml": "string",
}

_TSQL_TO_PYTHON: dict[str, str] = {
    "int": "int",
    "bigint": "int",
    "smallint": "int",
    "tinyint": "int",
    "bit": "bool",
    "float": "float",
    "real": "float",
    "decimal": "Decimal",
    "numeric": "Decimal",
    "money": "Decimal",
    "smallmoney": "Decimal",
    "char": "str",
    "varchar": "str",
    "nchar": "str",
    "nvarchar": "str",
    "text": "str",
    "ntext": "str",
    "datetime": "datetime",
    "datetime2": "datetime",
    "date": "date",
    "time": "time",
    "datetimeoffset": "datetime",
    "uniqueidentifier": "UUID",
    "varbinary": "bytes",
    "binary": "bytes",
    "image": "bytes",
    "xml": "str",
}


def _base_type(t: str) -> str:
    return re.split(r"[\s(]", t.strip())[0].lower()


def filter_csharp_type(t: str) -> str:
    return _TSQL_TO_CSHARP.get(_base_type(t), "object")


def filter_python_type(t: str) -> str:
    return _TSQL_TO_PYTHON.get(_base_type(t), "Any")


def filter_pascal_case(s: str) -> str:
    return "".join(w.capitalize() for w in re.split(r"[\s_\-]+", s) if w)


def filter_snake_case(s: str) -> str:
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", s)
    s = re.sub(r"([a-z\d])([A-Z])", r"\1_\2", s)
    return s.lower()


# ── Renderer ─────────────────────────────────────────────────────────────────

_PER_OBJECT_KEYS = ("tables", "views", "procedures", "functions", "synonyms", "indexes", "types")
_SINGULAR = {
    "tables": "table",
    "views": "view",
    "procedures": "procedure",
    "functions": "function",
    "synonyms": "synonym",
    "indexes": "index",
    "types": "type",
}


def _make_env(template_dir: Path) -> Environment:
    env = Environment(
        loader=FileSystemLoader(str(template_dir)),
        undefined=StrictUndefined,
        keep_trailing_newline=True,
    )
    env.filters["csharp_type"] = filter_csharp_type
    env.filters["python_type"] = filter_python_type
    env.filters["pascal_case"] = filter_pascal_case
    env.filters["snake_case"] = filter_snake_case
    env.tests["match"] = lambda value, pattern: bool(
        re.search(pattern, value if isinstance(value, str) else str(value))
    )
    return env


def render_templates(
    template_dir: Path,
    context: dict[str, Any],
    output_dir: Path,
) -> list[Path]:
    """Render every *.j2 file under template_dir into output_dir.

    If the template path contains ``{{ table.name }}`` (or view/procedure/…),
    one output file is generated per matching object.
    """
    env = _make_env(template_dir)
    written: list[Path] = []

    for j2_path in sorted(template_dir.rglob("*.j2")):
        rel = j2_path.relative_to(template_dir)
        rel_str = str(rel)
        template = env.get_template(rel_str.replace("\\", "/"))

        out_rel = rel_str[: -len(".j2")]  # strip .j2 suffix

        # Detect per-object template (path contains {{ <singular>.name }},
        # whitespace-tolerant so "{{ table.name }}" and "{{table.name}}" both match).
        matched_key: str | None = None
        token_re: re.Pattern[str] | None = None
        for plural_key, singular in _SINGULAR.items():
            pat = re.compile(r"\{\{\s*" + re.escape(singular) + r"\.name\s*\}\}")
            if pat.search(rel_str):
                matched_key = plural_key
                token_re = pat
                break

        if matched_key is not None:
            singular = _SINGULAR[matched_key]
            assert token_re is not None
            for obj in context.get(matched_key, []):
                obj_out = token_re.sub(obj["name"], out_rel)
                dest = output_dir / obj_out
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(
                    template.render(**context, **{singular: obj}), encoding="utf-8"
                )
                written.append(dest)
        else:
            dest = output_dir / out_rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(template.render(**context), encoding="utf-8")
            written.append(dest)

    return written
