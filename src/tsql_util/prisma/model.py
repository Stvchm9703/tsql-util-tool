"""Intermediate AST dataclasses for Prisma schema generation.

These are pure data containers produced by ``mapper.build_prisma_schema`` and
consumed by ``emitter.emit_prisma`` — mirroring how ``diff/`` separates the
structural change objects from ``sql_emitter``. No behaviour lives here.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class PrismaField:
    name: str
    db_name: str | None  # original DB name when sanitized (drives field-level @map)
    type: str  # prisma scalar, e.g. "Int", "String"
    optional: bool  # renders a trailing "?"
    attrs: list[str] = field(default_factory=list)  # @id/@unique/@default/native type
    doc: str | None = None  # triple-slash doc text (without the leading ///)


@dataclass
class PrismaModel:
    name: str
    db_name: str | None  # original DB table name when sanitized (drives @@map)
    fields: list[PrismaField] = field(default_factory=list)
    block_attrs: list[str] = field(default_factory=list)  # @@id/@@unique/@@index/@@schema
    schema: str = "dbo"
    is_view: bool = False
    doc: str | None = None  # header doc comment for the block


@dataclass
class PrismaSchema:
    datasource: dict  # provider/url/schemas info (emitter formats)
    generator: dict  # provider/previewFeatures info (emitter formats)
    models: list[PrismaModel] = field(default_factory=list)
    views: list[PrismaModel] = field(default_factory=list)
    schemas: list[str] = field(default_factory=list)  # sorted unique schema names
    emit_views: bool = False
