"""Path conventions for description-file output."""

from pathlib import Path

META_FILENAME = "meta.toml"
TABLES_DIR = "tables"
VIEWS_DIR = "views"
PROCEDURES_DIR = "procedures"
FUNCTIONS_DIR = "functions"
INDEXES_DIR = "indexes"
TYPES_DIR = "types"
SYNONYMS_DIR = "synonyms"


def meta_path(root: Path) -> Path:
    return root / META_FILENAME


def table_path(root: Path, schema: str, name: str) -> Path:
    return root / TABLES_DIR / f"{schema}.{name}.toml"


def view_path(root: Path, schema: str, name: str) -> Path:
    return root / VIEWS_DIR / f"{schema}.{name}.toml"


def procedure_path(root: Path, schema: str, name: str) -> Path:
    return root / PROCEDURES_DIR / f"{schema}.{name}.toml"


def function_path(root: Path, schema: str, name: str) -> Path:
    return root / FUNCTIONS_DIR / f"{schema}.{name}.toml"


def index_path(root: Path, schema: str, table: str, name: str) -> Path:
    return root / INDEXES_DIR / f"{schema}.{table}.{name}.toml"


def type_path(root: Path, schema: str, name: str) -> Path:
    return root / TYPES_DIR / f"{schema}.{name}.toml"


def synonym_path(root: Path, schema: str, name: str) -> Path:
    return root / SYNONYMS_DIR / f"{schema}.{name}.toml"
