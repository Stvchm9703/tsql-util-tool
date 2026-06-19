"""Prisma schema generation from parsed T-SQL descriptions."""

from tsql_util.prisma.emitter import emit_prisma
from tsql_util.prisma.mapper import build_prisma_schema

__all__ = ["build_prisma_schema", "emit_prisma"]
