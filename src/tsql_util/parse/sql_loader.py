from pathlib import Path


def discover_sql_files(root: Path) -> list[Path]:
    """Recursively list every `.sql` file under `root`, sorted for determinism."""
    return sorted(root.rglob("*.sql"))


def read_sql_file(path: Path) -> str:
    """Read a `.sql` file as text, tolerating UTF-8 BOM (common from SSMS exports)."""
    return path.read_text(encoding="utf-8-sig")
