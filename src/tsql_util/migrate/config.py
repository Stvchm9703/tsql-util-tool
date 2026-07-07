"""Configuration for the migrate module (read/write migrate.toml)."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import tomlkit
from tomlkit import aot, comment, document, nl, table

from tsql_util.migrate import layout


@dataclass
class DataSyncTable:
    """One `[[data_sync.tables]]` entry: a table synced by the `datasync` command."""

    table: str
    key_columns: list[str] = field(default_factory=list)


@dataclass
class MigrateConfig:
    migrations_dir: str = layout.MIGRATIONS_DIRNAME
    schema_file: str = layout.SCHEMA_FILENAME
    tracking_schema: str = layout.DEFAULT_TRACKING_SCHEMA
    tracking_table: str = layout.DEFAULT_TRACKING_TABLE
    data_sync_tables: list[DataSyncTable] = field(default_factory=list)


def write_config(cfg: MigrateConfig, root: Path) -> Path:
    """Write migrate.toml under root; return the config path."""
    doc = document()
    doc.add(comment("tsql-util migrate configuration"))
    doc.add(comment("DB credentials come from .env, not here."))
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    doc.add(comment(f"Generated: {now}"))
    doc.add(nl())

    m = table()
    m["migrations_dir"] = cfg.migrations_dir
    m["schema_file"] = cfg.schema_file
    m["tracking_schema"] = cfg.tracking_schema
    m["tracking_table"] = cfg.tracking_table
    doc["migrate"] = m

    if cfg.data_sync_tables:
        tables_aot = aot()
        for entry in cfg.data_sync_tables:
            t = table()
            t["table"] = entry.table
            t["key_columns"] = entry.key_columns
            tables_aot.append(t)
        ds = table()
        ds["tables"] = tables_aot
        doc["data_sync"] = ds

    target = layout.config_path(root)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(tomlkit.dumps(doc), encoding="utf-8")
    return target


def read_config(root: Path) -> MigrateConfig:
    """Read migrate.toml from root; return a MigrateConfig with defaults."""
    path = layout.config_path(root)
    with path.open("rb") as f:
        data = tomllib.load(f)
    m = data.get("migrate", {})
    defaults = MigrateConfig()

    raw_tables = data.get("data_sync", {}).get("tables", [])
    data_sync_tables = [
        DataSyncTable(
            table=t["table"],
            key_columns=list(t.get("key_columns", [])),
        )
        for t in raw_tables
    ]

    return MigrateConfig(
        migrations_dir=m.get("migrations_dir", defaults.migrations_dir),
        schema_file=m.get("schema_file", defaults.schema_file),
        tracking_schema=m.get("tracking_schema", defaults.tracking_schema),
        tracking_table=m.get("tracking_table", defaults.tracking_table),
        data_sync_tables=data_sync_tables,
    )


def resolved_migrations_dir(root: Path, cfg: MigrateConfig) -> Path:
    return root / cfg.migrations_dir


def resolved_schema_file(root: Path, cfg: MigrateConfig) -> Path:
    return root / cfg.schema_file
