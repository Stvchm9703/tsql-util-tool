"""Scaffold a starter template directory from the bundled _starter resources."""

from __future__ import annotations

import shutil
from pathlib import Path

_STARTER_DIR = Path(__file__).parent / "_starter"


def scaffold(output: Path) -> list[Path]:
    """Copy all files from _starter into output; return list of written paths."""
    output.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for src in sorted(_STARTER_DIR.rglob("*")):
        if src.is_dir():
            continue
        rel = src.relative_to(_STARTER_DIR)
        dest = output / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        written.append(dest)
    return written
