"""Scaffold a new migrate project directory from the bundled _starter resources."""

from __future__ import annotations

import shutil
from pathlib import Path

from tsql_util.migrate import config, layout

_STARTER_DIR = Path(__file__).parent / "_starter"


def init_project(root: Path, *, force: bool = False) -> list[Path]:
    """Initialise a migrate project at root.

    Copies all files from _starter/ preserving structure, then writes
    migrate.toml via config.write_config.  Raises FileExistsError if
    migrate.toml already exists and force is False.
    """
    cfg_path = layout.config_path(root)
    if cfg_path.exists() and not force:
        raise FileExistsError(str(cfg_path))

    root.mkdir(parents=True, exist_ok=True)

    written: list[Path] = []
    for src in sorted(_STARTER_DIR.rglob("*")):
        if src.is_dir():
            continue
        rel = src.relative_to(_STARTER_DIR)
        dest = root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        written.append(dest)

    toml_path = config.write_config(config.MigrateConfig(), root)
    written.append(toml_path)
    return written
