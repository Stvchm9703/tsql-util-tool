# TSql Util Tool — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` (recommended) or `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Python CLI (`tsql-util`) that parses Microsoft SQL Server 2017 T-SQL DDL into structured TOML "description files", diffs two description sets to emit a stateless ALTER/CREATE/DROP migration script, backs up live DBs once a Docker SQL Server is available, and renders descriptions through Jinja2 templates to generate arbitrary code/docs (C#/Python DAOs, Markdown schema reference, etc.).

**Architecture:** Pure-functional core where each capability is a separate module under `src/tsql_util/`. The TOML description schema is the canonical interchange format — every capability either produces or consumes it. `sqlglot` parses DDL into AST, a thin schema layer (`src/tsql_util/schema/`) holds typed dataclasses, `tomlkit` round-trips TOML with comments, `networkx` builds the object dependency graph for ordered restore and diff emission. CLI assembled with `typer`; `rich` provides progress bars.

**Tech Stack:** Python 3.13, uv (deps), ruff (lint), pytest (tests), typer + rich (CLI), sqlglot (parse), tomlkit (TOML round-trip), jinja2 (templates), networkx (dep graph), pyodbc (deferred — P3 live DB).

---

## Context

The project at `/Users/stephencheng/props_repo/tsql-util-tool` is currently a blank `uv` Python scaffold. The user (PM with backend knowledge) needs this tool to accelerate maintenance of legacy T-SQL projects on MS SQL 2017 — managed manually by the team today (no schema-version tracking). Goals (priority order):

1. **P1 — Parse → Description** (file-only)
2. **P2 — Migration / diff** (stateless; description-A vs description-B → SQL script)
3. **P3 — Backup** (live DB → description + CSV data; deferred until Docker MS SQL image is ready)
4. **P4 — Generate template** (description + Jinja2 template → DBO file: source code or docs)

The user will provide a Docker MS SQL 2017 image and `.env` later for P3. P4's "DBO file" is intentionally template-driven — the tool exposes parsed structure as a Jinja context and the user's template decides language/format.

---

## Global Conventions

**TDD discipline (applies to every task in this plan):** Red → Green → Refactor → Commit. Every task must (1) add a failing pytest, (2) verify it fails, (3) implement minimal code to pass, (4) verify it passes, (5) commit. Tasks are written with full test code; do not skip the failing-first step even when the task feels trivial.

**Commit cadence:** One commit per task (atomic). Conventional Commits: `feat:`, `fix:`, `test:`, `chore:`, `docs:`. No `--no-verify`.

**Style:** `ruff check --fix` and `ruff format` before every commit. Line length 100. Type hints everywhere.

**Tests:** `pytest -v` from project root. Fixtures live in `tests/fixtures/`. No mocks for sqlglot or tomlkit — they're pure libraries; round-trip them.

**Description schema versioning:** The top-level `meta.toml` includes `[tool].schema_version`. Bump when description shape changes; readers must reject unknown versions.

---

## File Structure

```
src/tsql_util/
  __init__.py
  cli.py                          # typer app & subcommand entry points
  schema/                         # typed description dataclasses
    __init__.py
    base.py                       # common types: Identifier, Column, Constraint
    meta.py                       # DatabaseMeta
    table.py                      # TableDescription
    view.py                       # ViewDescription
    type_.py                      # UserTypeDescription (CREATE TYPE)
    synonym.py                    # SynonymDescription
    index.py                      # IndexDescription
    function.py                   # FunctionDescription
    procedure.py                  # ProcedureDescription
  parse/
    __init__.py
    sql_loader.py                 # discover + read .sql files
    sqlglot_facade.py             # parse via sqlglot, normalize dialect=tsql
    table_parser.py
    view_parser.py
    type_parser.py
    synonym_parser.py
    index_parser.py
    function_parser.py            # preserves raw body
    procedure_parser.py           # preserves raw body
    meta_parser.py
    dependency.py                 # build object dependency graph (networkx)
  describe/
    __init__.py
    writer.py                     # tomlkit emit with header comments per file
    reader.py                     # tomlkit read → schema objects
    layout.py                     # path conventions (tables/<schema>.<name>.toml)
  diff/
    __init__.py
    table_diff.py                 # column-level: add/drop/alter
    object_diff.py                # whole-replace for views/procs/funcs/types/synonyms
    index_diff.py
    sql_emitter.py                # produce ALTER/CREATE/DROP T-SQL, ordered by deps
  backup/                         # P3
    __init__.py
    connector.py                  # pyodbc connection factory; .env-based
    ddl_extractor.py              # sys.* / INFORMATION_SCHEMA → schema objects
    data_dumper.py                # table → CSV with rich progress bar
  restore/                        # P3
    __init__.py
    runner.py                     # apply description to live DB in dep order
  generate/                       # P4
    __init__.py
    renderer.py                   # jinja2 environment + filters
    context.py                    # description tree → Jinja-friendly dict
    init_template.py              # scaffold minimal example template

tests/
  fixtures/
    ddl/                          # sample .sql input
      tables/, views/, ...
    desc/                         # expected TOML output
    templates/                    # sample Jinja templates
  parse/
  describe/
  diff/
  generate/
  cli/
docs/
  description-schema.md           # human reference for the TOML shape
  templates/                      # examples: csharp_dao/, python_dataclass/, markdown_doc/
```

---

## Description Schema (TOML)

All schemas freeze in **Task 1.3**. Below is the canonical shape; later parsers must produce exactly this.

**`meta.toml`** (top of every description directory):
```toml
# tsql-util description: database metadata
# Generated: 2026-05-03T10:00:00Z

[database]
name = "MyDatabase"
collation = "SQL_Latin1_General_CP1_CI_AS"
compatibility_level = 140  # SQL Server 2017

[tool]
schema_version = 1
backup_time = "2026-05-03T10:00:00Z"  # ISO 8601 UTC
source = "parse"                       # "parse" | "backup"
sqlglot_version = "25.x.y"
```

**`tables/<schema>.<name>.toml`:**
```toml
# Table: dbo.Users
# Source: tests/fixtures/ddl/tables/Users.sql
# Parsed: 2026-05-03T10:00:00Z

[table]
schema = "dbo"
name = "Users"

[[table.columns]]
name = "Id"
data_type = "INT"
nullable = false
identity = { seed = 1, increment = 1 }

[[table.columns]]
name = "Email"
data_type = "NVARCHAR(255)"
nullable = false
default = "''"  # quoted SQL literal

[[table.constraints]]
type = "primary_key"
name = "PK_Users"
columns = ["Id"]
clustered = true

[[table.constraints]]
type = "foreign_key"
name = "FK_Users_Org"
columns = ["OrgId"]
ref_schema = "dbo"
ref_table = "Organizations"
ref_columns = ["Id"]
on_delete = "NO ACTION"
on_update = "NO ACTION"

[dependencies]
references = ["dbo.Organizations"]
```

**`views/<schema>.<name>.toml`, `functions/...`, `procedures/...`** — body preserved verbatim:
```toml
[view]               # or [function] / [procedure]
schema = "dbo"
name = "ActiveUsers"
body = """
CREATE VIEW dbo.ActiveUsers AS
SELECT Id, Email FROM dbo.Users WHERE IsActive = 1
"""

[dependencies]
references = ["dbo.Users"]
```

**`indexes/<schema>.<table>.<name>.toml`:**
```toml
[index]
schema = "dbo"
table = "Users"
name = "IX_Users_Email"
unique = true
clustered = false
columns = [
  { name = "Email", direction = "ASC" },
]
include = []
filter = ""

[dependencies]
references = ["dbo.Users"]
```

**`types/<schema>.<name>.toml`, `synonyms/<schema>.<name>.toml`:** analogous, minimal fields.

---

# Phase 1 — Parse → Description (P1)

### Task 1.1: Project skeleton & dev tooling

**Files:**
- Modify: `pyproject.toml`
- Create: `src/tsql_util/__init__.py`
- Create: `tests/__init__.py`
- Create: `.python-version` (already present, verify `3.13`)
- Modify: `main.py` → delete (entry point will be CLI)
- Create: `ruff.toml`

- [ ] **Step 1: Add deps via uv**

```bash
uv add typer rich sqlglot tomlkit networkx jinja2
uv add --dev pytest pytest-cov ruff
```

- [ ] **Step 2: Configure ruff**

Create `ruff.toml`:
```toml
line-length = 100
target-version = "py313"

[lint]
select = ["E", "F", "I", "B", "UP", "N", "SIM", "TID"]
ignore = ["E501"]

[lint.per-file-ignores]
"tests/**" = ["B", "N"]
```

- [ ] **Step 3: Configure pyproject for src/ layout**

Edit `pyproject.toml`:
```toml
[project]
name = "tsql-util-tool"
version = "0.1.0"
description = "T-SQL DDL parse / diff / backup / template-generate CLI for MS SQL 2017"
requires-python = ">=3.13"
dependencies = [
  "typer>=0.12",
  "rich>=13",
  "sqlglot>=25",
  "tomlkit>=0.13",
  "networkx>=3",
  "jinja2>=3",
]

[project.scripts]
tsql-util = "tsql_util.cli:app"

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/tsql_util"]

[tool.pytest.ini_options]
pythonpath = ["src"]
testpaths = ["tests"]
```

- [ ] **Step 4: Verify install + smoke test**

```bash
uv sync
uv run pytest -v --collect-only   # expect "no tests collected" without error
uv run ruff check .
```
Expected: clean exit codes.

- [ ] **Step 5: Commit**

```bash
git rm main.py
git add pyproject.toml uv.lock ruff.toml src/tsql_util/__init__.py tests/__init__.py
git commit -m "chore: scaffold project with uv, typer, sqlglot, tomlkit"
```

---

### Task 1.2: CLI skeleton with `parse` stub

**Files:**
- Create: `src/tsql_util/cli.py`
- Create: `tests/cli/test_cli_smoke.py`

- [ ] **Step 1: Write failing CLI smoke test**

`tests/cli/test_cli_smoke.py`:
```python
from typer.testing import CliRunner
from tsql_util.cli import app

runner = CliRunner()

def test_help_lists_subcommands():
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    for cmd in ("parse", "diff", "backup", "restore", "generate", "init-template"):
        assert cmd in result.stdout

def test_parse_help():
    result = runner.invoke(app, ["parse", "--help"])
    assert result.exit_code == 0
    assert "ddl-dir" in result.stdout.lower()
```

- [ ] **Step 2: Run test, expect ImportError**

```bash
uv run pytest tests/cli/test_cli_smoke.py -v
```
Expected: ModuleNotFoundError: tsql_util.cli.

- [ ] **Step 3: Implement minimal CLI**

`src/tsql_util/cli.py`:
```python
from pathlib import Path
import typer

app = typer.Typer(help="T-SQL DDL parse / diff / backup / template-generate utility.")

@app.command()
def parse(
    ddl_dir: Path = typer.Argument(..., exists=True, file_okay=False),
    output: Path = typer.Option(..., "-o", "--output", file_okay=False),
) -> None:
    """Parse a directory of .sql DDL files into TOML description files."""
    typer.echo(f"parse {ddl_dir} -> {output}  (not implemented)")
    raise typer.Exit(code=1)

@app.command()
def diff(a: Path, b: Path, output: Path = typer.Option(..., "-o", "--output")) -> None:
    """Diff two description directories; emit ALTER/CREATE/DROP SQL."""
    raise typer.Exit(code=1)

@app.command()
def backup(output: Path = typer.Option(..., "-o", "--output")) -> None:
    """Back up a live MS SQL database to a description directory + CSV data."""
    raise typer.Exit(code=1)

@app.command()
def restore(desc_dir: Path = typer.Argument(..., exists=True)) -> None:
    """Restore a database from a description directory."""
    raise typer.Exit(code=1)

@app.command()
def generate(
    desc_dir: Path = typer.Argument(..., exists=True),
    template: Path = typer.Option(..., "--template"),
    output: Path = typer.Option(..., "-o", "--output"),
) -> None:
    """Render description files through Jinja2 templates."""
    raise typer.Exit(code=1)

@app.command("init-template")
def init_template(output: Path = typer.Option(..., "-o", "--output")) -> None:
    """Scaffold a minimal example template directory."""
    raise typer.Exit(code=1)
```

- [ ] **Step 4: Run test, expect pass**

```bash
uv run pytest tests/cli/test_cli_smoke.py -v
```
Expected: 2 passed.

- [ ] **Step 5: Commit**

```bash
git add src/tsql_util/cli.py tests/cli/__init__.py tests/cli/test_cli_smoke.py
git commit -m "feat(cli): wire typer app with subcommand stubs"
```

---

### Task 1.3: Description schema dataclasses

**Files:**
- Create: `src/tsql_util/schema/base.py`
- Create: `src/tsql_util/schema/meta.py`
- Create: `src/tsql_util/schema/table.py`
- Create: `src/tsql_util/schema/view.py`
- Create: `src/tsql_util/schema/procedure.py`
- Create: `src/tsql_util/schema/function.py`
- Create: `src/tsql_util/schema/type_.py`
- Create: `src/tsql_util/schema/synonym.py`
- Create: `src/tsql_util/schema/index.py`
- Create: `src/tsql_util/schema/__init__.py`
- Create: `tests/schema/test_schema_construction.py`

- [ ] **Step 1: Write failing test for schema construction & equality**

`tests/schema/test_schema_construction.py`:
```python
from tsql_util.schema import (
    Column, Constraint, ConstraintType, ForeignKeyRef, Identifier,
    TableDescription, ViewDescription, IndexDescription, IndexColumn,
    DatabaseMeta, ToolMeta,
)

def test_table_description_equality():
    t1 = TableDescription(
        schema="dbo", name="Users",
        columns=[Column(name="Id", data_type="INT", nullable=False)],
        constraints=[Constraint(type=ConstraintType.PRIMARY_KEY, name="PK_Users", columns=["Id"], clustered=True)],
        dependencies_references=[],
    )
    t2 = TableDescription(
        schema="dbo", name="Users",
        columns=[Column(name="Id", data_type="INT", nullable=False)],
        constraints=[Constraint(type=ConstraintType.PRIMARY_KEY, name="PK_Users", columns=["Id"], clustered=True)],
        dependencies_references=[],
    )
    assert t1 == t2
    assert t1.qualified_name == "dbo.Users"

def test_foreign_key_constraint():
    c = Constraint(
        type=ConstraintType.FOREIGN_KEY, name="FK_Users_Org", columns=["OrgId"],
        fk=ForeignKeyRef(ref_schema="dbo", ref_table="Organizations", ref_columns=["Id"],
                         on_delete="NO ACTION", on_update="NO ACTION"),
    )
    assert c.fk.ref_table == "Organizations"

def test_meta():
    m = DatabaseMeta(
        name="MyDb", collation="SQL_Latin1_General_CP1_CI_AS", compatibility_level=140,
        tool=ToolMeta(schema_version=1, backup_time="2026-05-03T10:00:00Z",
                      source="parse", sqlglot_version="25.0.0"),
    )
    assert m.tool.schema_version == 1
```

- [ ] **Step 2: Run test, expect ImportError**

- [ ] **Step 3: Implement dataclasses**

`src/tsql_util/schema/base.py`:
```python
from dataclasses import dataclass, field
from enum import Enum

@dataclass(frozen=True)
class Identifier:
    schema: str
    name: str
    @property
    def qualified(self) -> str:
        return f"{self.schema}.{self.name}"

@dataclass
class Identity:
    seed: int = 1
    increment: int = 1

@dataclass
class Column:
    name: str
    data_type: str
    nullable: bool = True
    default: str | None = None
    identity: Identity | None = None
    computed: str | None = None  # expression for computed columns

class ConstraintType(str, Enum):
    PRIMARY_KEY = "primary_key"
    UNIQUE = "unique"
    FOREIGN_KEY = "foreign_key"
    CHECK = "check"
    DEFAULT = "default"

@dataclass
class ForeignKeyRef:
    ref_schema: str
    ref_table: str
    ref_columns: list[str]
    on_delete: str = "NO ACTION"
    on_update: str = "NO ACTION"

@dataclass
class Constraint:
    type: ConstraintType
    name: str
    columns: list[str] = field(default_factory=list)
    clustered: bool | None = None     # PK/UQ
    fk: ForeignKeyRef | None = None    # FOREIGN_KEY
    expression: str | None = None      # CHECK / DEFAULT
```

`src/tsql_util/schema/table.py`:
```python
from dataclasses import dataclass, field
from .base import Column, Constraint

@dataclass
class TableDescription:
    schema: str
    name: str
    columns: list[Column] = field(default_factory=list)
    constraints: list[Constraint] = field(default_factory=list)
    dependencies_references: list[str] = field(default_factory=list)
    @property
    def qualified_name(self) -> str:
        return f"{self.schema}.{self.name}"
```

`src/tsql_util/schema/view.py`, `procedure.py`, `function.py`:
```python
# view.py
from dataclasses import dataclass, field

@dataclass
class ViewDescription:
    schema: str
    name: str
    body: str
    dependencies_references: list[str] = field(default_factory=list)
    @property
    def qualified_name(self) -> str:
        return f"{self.schema}.{self.name}"
```
(Procedure/Function: same shape with optional `parameters: list[Parameter]` — define `Parameter(name, data_type, direction: Literal["in","out","inout"], default: str | None)` in `base.py`.)

`src/tsql_util/schema/index.py`:
```python
from dataclasses import dataclass, field
from typing import Literal

@dataclass
class IndexColumn:
    name: str
    direction: Literal["ASC", "DESC"] = "ASC"

@dataclass
class IndexDescription:
    schema: str
    table: str
    name: str
    unique: bool = False
    clustered: bool = False
    columns: list[IndexColumn] = field(default_factory=list)
    include: list[str] = field(default_factory=list)
    filter: str | None = None
    dependencies_references: list[str] = field(default_factory=list)
```

`src/tsql_util/schema/type_.py`, `synonym.py`: minimal — schema, name, body for type; schema, name, target_schema, target_name for synonym.

`src/tsql_util/schema/meta.py`:
```python
from dataclasses import dataclass
from typing import Literal

@dataclass
class ToolMeta:
    schema_version: int
    backup_time: str            # ISO 8601 UTC
    source: Literal["parse", "backup"]
    sqlglot_version: str

@dataclass
class DatabaseMeta:
    name: str
    collation: str | None = None
    compatibility_level: int | None = None
    tool: ToolMeta | None = None
```

`src/tsql_util/schema/__init__.py`: re-export all public names.

- [ ] **Step 4: Run test, expect pass**

```bash
uv run pytest tests/schema/ -v
```

- [ ] **Step 5: Commit**

```bash
git add src/tsql_util/schema/ tests/schema/
git commit -m "feat(schema): add typed description dataclasses for all object types"
```

---

### Task 1.4: SQL loader & sqlglot facade

**Files:**
- Create: `src/tsql_util/parse/sql_loader.py`
- Create: `src/tsql_util/parse/sqlglot_facade.py`
- Create: `tests/fixtures/ddl/tables/Users.sql`
- Create: `tests/parse/test_sql_loader.py`
- Create: `tests/parse/test_sqlglot_facade.py`

- [ ] **Step 1: Create test fixture**

`tests/fixtures/ddl/tables/Users.sql`:
```sql
CREATE TABLE dbo.Users (
    Id INT IDENTITY(1,1) NOT NULL,
    Email NVARCHAR(255) NOT NULL,
    CreatedAt DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT PK_Users PRIMARY KEY CLUSTERED (Id),
    CONSTRAINT UQ_Users_Email UNIQUE (Email)
);
```

- [ ] **Step 2: Write failing tests**

`tests/parse/test_sql_loader.py`:
```python
from pathlib import Path
from tsql_util.parse.sql_loader import discover_sql_files, read_sql_file

FIXTURES = Path(__file__).parent.parent / "fixtures" / "ddl"

def test_discover_finds_sql_files():
    files = discover_sql_files(FIXTURES)
    names = [f.name for f in files]
    assert "Users.sql" in names

def test_read_sql_file_returns_text():
    f = next(f for f in discover_sql_files(FIXTURES) if f.name == "Users.sql")
    content = read_sql_file(f)
    assert "CREATE TABLE" in content
```

`tests/parse/test_sqlglot_facade.py`:
```python
from tsql_util.parse.sqlglot_facade import parse_statements
import sqlglot.expressions as exp

def test_parse_returns_create_table_node():
    sql = "CREATE TABLE dbo.Users (Id INT NOT NULL);"
    stmts = parse_statements(sql)
    assert len(stmts) == 1
    assert isinstance(stmts[0], exp.Create)
    assert stmts[0].kind == "TABLE"
```

- [ ] **Step 3: Run, expect failure**

- [ ] **Step 4: Implement**

`src/tsql_util/parse/sql_loader.py`:
```python
from pathlib import Path

def discover_sql_files(root: Path) -> list[Path]:
    return sorted(root.rglob("*.sql"))

def read_sql_file(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")  # tolerate BOM common from SSMS
```

`src/tsql_util/parse/sqlglot_facade.py`:
```python
import sqlglot
from sqlglot.expressions import Expression

DIALECT = "tsql"

def parse_statements(sql: str) -> list[Expression]:
    return [s for s in sqlglot.parse(sql, dialect=DIALECT) if s is not None]
```

- [ ] **Step 5: Run, expect pass; commit**

```bash
uv run pytest tests/parse/ -v
git add src/tsql_util/parse/sql_loader.py src/tsql_util/parse/sqlglot_facade.py \
        src/tsql_util/parse/__init__.py \
        tests/parse/__init__.py tests/parse/test_sql_loader.py \
        tests/parse/test_sqlglot_facade.py tests/fixtures/ddl/tables/Users.sql
git commit -m "feat(parse): add sql loader + sqlglot facade for tsql dialect"
```

---

### Task 1.5: Table parser

**Files:**
- Create: `src/tsql_util/parse/table_parser.py`
- Create: `tests/parse/test_table_parser.py`
- Modify: `tests/fixtures/ddl/tables/Users.sql` (already exists)
- Create: `tests/fixtures/ddl/tables/Orders.sql`

- [ ] **Step 1: Add a second fixture covering FK + identity**

`tests/fixtures/ddl/tables/Orders.sql`:
```sql
CREATE TABLE dbo.Orders (
    Id INT IDENTITY(1,1) NOT NULL,
    UserId INT NOT NULL,
    Total DECIMAL(18,2) NOT NULL,
    CONSTRAINT PK_Orders PRIMARY KEY CLUSTERED (Id),
    CONSTRAINT FK_Orders_Users FOREIGN KEY (UserId)
        REFERENCES dbo.Users(Id) ON DELETE NO ACTION ON UPDATE NO ACTION
);
```

- [ ] **Step 2: Write failing test**

`tests/parse/test_table_parser.py`:
```python
from pathlib import Path
from tsql_util.parse.sqlglot_facade import parse_statements
from tsql_util.parse.sql_loader import read_sql_file
from tsql_util.parse.table_parser import parse_table
from tsql_util.schema import ConstraintType

FIXTURES = Path(__file__).parent.parent / "fixtures" / "ddl" / "tables"

def test_parse_users_table():
    stmt = parse_statements(read_sql_file(FIXTURES / "Users.sql"))[0]
    t = parse_table(stmt)
    assert t.schema == "dbo"
    assert t.name == "Users"
    assert [c.name for c in t.columns] == ["Id", "Email", "CreatedAt"]
    id_col = t.columns[0]
    assert id_col.identity is not None
    assert id_col.identity.seed == 1 and id_col.identity.increment == 1
    assert id_col.nullable is False

def test_parse_orders_with_fk():
    stmt = parse_statements(read_sql_file(FIXTURES / "Orders.sql"))[0]
    t = parse_table(stmt)
    fk = next(c for c in t.constraints if c.type == ConstraintType.FOREIGN_KEY)
    assert fk.fk.ref_schema == "dbo"
    assert fk.fk.ref_table == "Users"
    assert fk.fk.ref_columns == ["Id"]
    assert "dbo.Users" in t.dependencies_references

def test_parse_pk_clustered():
    stmt = parse_statements(read_sql_file(FIXTURES / "Users.sql"))[0]
    t = parse_table(stmt)
    pk = next(c for c in t.constraints if c.type == ConstraintType.PRIMARY_KEY)
    assert pk.clustered is True
    assert pk.columns == ["Id"]
```

- [ ] **Step 3: Run, expect failure**

- [ ] **Step 4: Implement**

`src/tsql_util/parse/table_parser.py`:
```python
from sqlglot import expressions as exp
from tsql_util.schema import (
    Column, Constraint, ConstraintType, ForeignKeyRef,
    Identity, TableDescription,
)

def parse_table(node: exp.Create) -> TableDescription:
    if node.kind != "TABLE":
        raise ValueError(f"expected CREATE TABLE, got {node.kind}")
    schema_table = node.this  # exp.Schema
    table_name = schema_table.this  # exp.Table
    schema = (table_name.args.get("db") or exp.to_identifier("dbo")).name
    name = table_name.name

    columns: list[Column] = []
    constraints: list[Constraint] = []
    deps: list[str] = []

    for defn in schema_table.expressions:
        if isinstance(defn, exp.ColumnDef):
            columns.append(_column_from_def(defn))
        elif isinstance(defn, exp.Constraint | exp.PrimaryKey | exp.UniqueColumnConstraint | exp.ForeignKey):
            c = _constraint_from_node(defn)
            if c:
                constraints.append(c)
                if c.fk:
                    deps.append(f"{c.fk.ref_schema}.{c.fk.ref_table}")

    return TableDescription(
        schema=schema, name=name, columns=columns, constraints=constraints,
        dependencies_references=sorted(set(deps)),
    )

def _column_from_def(defn: exp.ColumnDef) -> Column:
    name = defn.name
    data_type = defn.args["kind"].sql(dialect="tsql") if defn.args.get("kind") else ""
    nullable = True
    default: str | None = None
    identity: Identity | None = None
    computed: str | None = None
    for c in defn.constraints or []:
        kind = c.kind
        if isinstance(kind, exp.NotNullColumnConstraint):
            nullable = False
        elif isinstance(kind, exp.DefaultColumnConstraint):
            default = kind.this.sql(dialect="tsql")
        elif isinstance(kind, exp.GeneratedAsIdentityColumnConstraint):
            seed = int(kind.args.get("start", exp.Literal.number(1)).this) if kind.args.get("start") else 1
            inc = int(kind.args.get("increment", exp.Literal.number(1)).this) if kind.args.get("increment") else 1
            identity = Identity(seed=seed, increment=inc)
        elif isinstance(kind, exp.ComputedColumnConstraint):
            computed = kind.this.sql(dialect="tsql")
    return Column(name=name, data_type=data_type, nullable=nullable, default=default,
                  identity=identity, computed=computed)

def _constraint_from_node(node: exp.Expression) -> Constraint | None:
    # Handles inline table-level constraints in T-SQL CREATE TABLE.
    name = node.args.get("this").name if node.args.get("this") and hasattr(node.args["this"], "name") else ""
    if isinstance(node, exp.PrimaryKey) or (isinstance(node, exp.Constraint) and isinstance(node.expressions[0], exp.PrimaryKey)):
        pk = node if isinstance(node, exp.PrimaryKey) else node.expressions[0]
        cols = [c.name for c in pk.expressions]
        clustered = (pk.args.get("options") or "").upper().find("CLUSTERED") != -1 if isinstance(pk.args.get("options"), str) else None
        return Constraint(type=ConstraintType.PRIMARY_KEY, name=name, columns=cols, clustered=clustered)
    if isinstance(node, exp.ForeignKey) or (isinstance(node, exp.Constraint) and any(isinstance(e, exp.ForeignKey) for e in node.expressions)):
        fk = node if isinstance(node, exp.ForeignKey) else next(e for e in node.expressions if isinstance(e, exp.ForeignKey))
        cols = [c.name for c in fk.expressions]
        ref = fk.args["reference"].this  # exp.Schema
        ref_tbl = ref.this
        ref_schema = (ref_tbl.args.get("db") or exp.to_identifier("dbo")).name
        ref_columns = [c.name for c in ref.expressions]
        on_delete = (fk.args.get("delete") or "NO ACTION").upper()
        on_update = (fk.args.get("update") or "NO ACTION").upper()
        return Constraint(
            type=ConstraintType.FOREIGN_KEY, name=name, columns=cols,
            fk=ForeignKeyRef(ref_schema=ref_schema, ref_table=ref_tbl.name,
                             ref_columns=ref_columns, on_delete=on_delete, on_update=on_update),
        )
    if isinstance(node, exp.UniqueColumnConstraint) or (isinstance(node, exp.Constraint) and any(isinstance(e, exp.UniqueColumnConstraint) for e in node.expressions)):
        uq = node if isinstance(node, exp.UniqueColumnConstraint) else next(e for e in node.expressions if isinstance(e, exp.UniqueColumnConstraint))
        cols = [c.name for c in uq.expressions]
        return Constraint(type=ConstraintType.UNIQUE, name=name, columns=cols)
    return None
```

> **Note for engineer:** sqlglot's exact AST shapes for T-SQL constraints can vary by version; if a test fails because of AST shape differences, drop into `python -c "import sqlglot; print(sqlglot.parse_one(open('Users.sql').read(), dialect='tsql').dump())"` and adjust the accessor paths. Do NOT change the test assertions — they reflect the desired schema output.

- [ ] **Step 5: Iterate until tests pass; commit**

```bash
uv run pytest tests/parse/test_table_parser.py -v
git add src/tsql_util/parse/table_parser.py tests/parse/test_table_parser.py \
        tests/fixtures/ddl/tables/Orders.sql
git commit -m "feat(parse): table parser with columns, PK/UQ/FK constraints, identity"
```

---

### Task 1.6: View / Function / Procedure parsers (body-preserving)

**Files:**
- Create: `src/tsql_util/parse/view_parser.py`
- Create: `src/tsql_util/parse/function_parser.py`
- Create: `src/tsql_util/parse/procedure_parser.py`
- Create: `tests/fixtures/ddl/views/ActiveUsers.sql`
- Create: `tests/fixtures/ddl/procedures/GetUserById.sql`
- Create: `tests/fixtures/ddl/functions/FullName.sql`
- Create: `tests/parse/test_body_preserving_parsers.py`

- [ ] **Step 1: Fixtures**

`tests/fixtures/ddl/views/ActiveUsers.sql`:
```sql
CREATE VIEW dbo.ActiveUsers AS
SELECT Id, Email FROM dbo.Users WHERE Email IS NOT NULL;
```

`tests/fixtures/ddl/procedures/GetUserById.sql`:
```sql
CREATE PROCEDURE dbo.GetUserById @id INT
AS
BEGIN
    SET NOCOUNT ON;
    SELECT * FROM dbo.Users WHERE Id = @id;
END;
```

`tests/fixtures/ddl/functions/FullName.sql`:
```sql
CREATE FUNCTION dbo.FullName(@first NVARCHAR(50), @last NVARCHAR(50))
RETURNS NVARCHAR(101)
AS
BEGIN
    RETURN @first + N' ' + @last;
END;
```

- [ ] **Step 2: Failing tests**

`tests/parse/test_body_preserving_parsers.py`:
```python
from pathlib import Path
from tsql_util.parse.sql_loader import read_sql_file
from tsql_util.parse.view_parser import parse_view_text
from tsql_util.parse.procedure_parser import parse_procedure_text
from tsql_util.parse.function_parser import parse_function_text

DDL = Path(__file__).parent.parent / "fixtures" / "ddl"

def test_view_preserves_body_and_extracts_deps():
    raw = read_sql_file(DDL / "views" / "ActiveUsers.sql")
    v = parse_view_text(raw)
    assert v.schema == "dbo" and v.name == "ActiveUsers"
    assert "SELECT" in v.body and "dbo.Users" in v.body
    assert "dbo.Users" in v.dependencies_references

def test_procedure_preserves_body_with_params():
    raw = read_sql_file(DDL / "procedures" / "GetUserById.sql")
    p = parse_procedure_text(raw)
    assert p.name == "GetUserById"
    assert any(prm.name == "@id" for prm in p.parameters)
    assert "BEGIN" in p.body
    assert "dbo.Users" in p.dependencies_references

def test_function_preserves_body():
    raw = read_sql_file(DDL / "functions" / "FullName.sql")
    f = parse_function_text(raw)
    assert f.name == "FullName"
    assert len(f.parameters) == 2
    assert "@first" in [p.name for p in f.parameters]
    assert "RETURN" in f.body.upper()
```

- [ ] **Step 3: Run; expect failures**

- [ ] **Step 4: Implement (sqlglot for header, raw text for body)**

Strategy: use sqlglot to parse the `CREATE VIEW`/`CREATE PROCEDURE`/`CREATE FUNCTION` header (name, schema, parameters), then preserve the **entire raw input** as `body`. This avoids sqlglot's known issues with complex T-SQL procedure bodies. Dependency extraction: regex over the raw body for `[schema.]identifier` patterns referenced after FROM/JOIN/EXEC/INTO, normalized through a known-objects pass later (Task 1.10).

`src/tsql_util/parse/view_parser.py`:
```python
import re
from tsql_util.parse.sqlglot_facade import parse_statements
from tsql_util.schema import ViewDescription

def parse_view_text(sql: str) -> ViewDescription:
    stmt = parse_statements(sql)[0]
    table = stmt.this.this  # Create -> Schema -> Table
    schema = (table.args.get("db").name if table.args.get("db") else "dbo")
    name = table.name
    return ViewDescription(
        schema=schema, name=name, body=sql.strip(),
        dependencies_references=_extract_object_refs(sql, exclude=f"{schema}.{name}"),
    )

_REF_RE = re.compile(r"\b(?:FROM|JOIN|INTO|EXEC|EXECUTE)\s+([A-Za-z_][\w]*\.[A-Za-z_][\w]*)", re.IGNORECASE)

def _extract_object_refs(sql: str, exclude: str) -> list[str]:
    refs = {m.group(1) for m in _REF_RE.finditer(sql)}
    refs.discard(exclude)
    return sorted(refs)
```

`src/tsql_util/parse/procedure_parser.py` & `function_parser.py`: similar shape; parse the parameter list (sqlglot exposes it on `exp.Create.this` for function/procedure), preserve full body.

> **Note:** if sqlglot fails to parse a particularly gnarly T-SQL procedure (dynamic SQL, MERGE, etc.), fall back to a regex-only header parse for `^CREATE\s+PROCEDURE\s+(?:\[?(\w+)\]?\.)?\[?(\w+)\]?\s*(\([^)]*\))?` and emit a warning. The body is preserved verbatim either way.

- [ ] **Step 5: Run; commit**

```bash
uv run pytest tests/parse/test_body_preserving_parsers.py -v
git add src/tsql_util/parse/view_parser.py src/tsql_util/parse/function_parser.py \
        src/tsql_util/parse/procedure_parser.py tests/parse/test_body_preserving_parsers.py \
        tests/fixtures/ddl/views/ tests/fixtures/ddl/procedures/ tests/fixtures/ddl/functions/
git commit -m "feat(parse): view/function/procedure parsers preserving raw body and params"
```

---

### Task 1.7: Index, Type, Synonym parsers

**Files:**
- Create: `src/tsql_util/parse/index_parser.py`
- Create: `src/tsql_util/parse/type_parser.py`
- Create: `src/tsql_util/parse/synonym_parser.py`
- Create: `tests/fixtures/ddl/indexes/IX_Users_Email.sql`
- Create: `tests/fixtures/ddl/types/EmailType.sql`
- Create: `tests/fixtures/ddl/synonyms/UsersSyn.sql`
- Create: `tests/parse/test_aux_parsers.py`

- [ ] **Step 1: Fixtures**

`tests/fixtures/ddl/indexes/IX_Users_Email.sql`:
```sql
CREATE UNIQUE NONCLUSTERED INDEX IX_Users_Email
    ON dbo.Users (Email ASC)
    WHERE Email IS NOT NULL;
```

`tests/fixtures/ddl/types/EmailType.sql`:
```sql
CREATE TYPE dbo.EmailType FROM NVARCHAR(255) NOT NULL;
```

`tests/fixtures/ddl/synonyms/UsersSyn.sql`:
```sql
CREATE SYNONYM dbo.UsersSyn FOR dbo.Users;
```

- [ ] **Step 2: Failing tests** (covering: index unique/clustered/filter/columns; type base type; synonym target). Full test code mirrors Task 1.5 style — assert each schema field.

- [ ] **Step 3-4: Implement** (sqlglot AST → schema dataclass for each).

- [ ] **Step 5: Commit**

```bash
git commit -m "feat(parse): index, type, synonym parsers"
```

---

### Task 1.8: Database meta parser

**Files:**
- Create: `src/tsql_util/parse/meta_parser.py`
- Create: `tests/parse/test_meta_parser.py`

Parses optional `CREATE DATABASE` / `ALTER DATABASE` statements; falls back to constants when absent (the user can override via CLI flag `--db-name`). Sets `tool.source = "parse"`, `tool.backup_time = datetime.now(UTC).isoformat()`, `tool.sqlglot_version = sqlglot.__version__`.

Test verifies meta produced when no DDL provided; meta extracted from `CREATE DATABASE` when present.

Commit: `feat(parse): database meta parser with parse-time tool fields`

---

### Task 1.9: Dependency graph builder

**Files:**
- Create: `src/tsql_util/parse/dependency.py`
- Create: `tests/parse/test_dependency.py`

- [ ] **Step 1: Failing test**

```python
from tsql_util.parse.dependency import build_dependency_graph, topological_order
from tsql_util.schema import TableDescription, ViewDescription

def test_topo_order_respects_fk():
    users = TableDescription(schema="dbo", name="Users")
    orders = TableDescription(schema="dbo", name="Orders", dependencies_references=["dbo.Users"])
    view = ViewDescription(schema="dbo", name="V", body="...", dependencies_references=["dbo.Orders"])
    g = build_dependency_graph([users, orders, view])
    order = topological_order(g)
    assert order.index("dbo.Users") < order.index("dbo.Orders") < order.index("dbo.V")

def test_cycle_detected():
    a = TableDescription(schema="dbo", name="A", dependencies_references=["dbo.B"])
    b = TableDescription(schema="dbo", name="B", dependencies_references=["dbo.A"])
    g = build_dependency_graph([a, b])
    import pytest
    from tsql_util.parse.dependency import DependencyCycleError
    with pytest.raises(DependencyCycleError):
        topological_order(g)
```

- [ ] **Step 4: Implement**

```python
import networkx as nx

class DependencyCycleError(RuntimeError): ...

def build_dependency_graph(objects: list) -> nx.DiGraph:
    g = nx.DiGraph()
    for o in objects:
        qn = f"{o.schema}.{o.name}"
        g.add_node(qn, obj=o)
    for o in objects:
        qn = f"{o.schema}.{o.name}"
        for ref in getattr(o, "dependencies_references", []):
            if ref != qn:
                g.add_edge(ref, qn)  # edge from dependency → dependent
    return g

def topological_order(g: nx.DiGraph) -> list[str]:
    if not nx.is_directed_acyclic_graph(g):
        raise DependencyCycleError(f"cycles: {list(nx.simple_cycles(g))[:3]}")
    return list(nx.topological_sort(g))
```

- [ ] **Step 5: Commit** `feat(parse): dependency graph + topological ordering via networkx`

---

### Task 1.10: TOML writer (with header comments)

**Files:**
- Create: `src/tsql_util/describe/writer.py`
- Create: `src/tsql_util/describe/layout.py`
- Create: `tests/describe/test_writer.py`

- [ ] **Step 1: Failing test (assert produced TOML round-trips and contains comments)**

```python
from pathlib import Path
import tomllib
from tsql_util.describe.writer import write_table
from tsql_util.schema import TableDescription, Column, Constraint, ConstraintType

def test_write_table_includes_header_comments(tmp_path: Path):
    t = TableDescription(
        schema="dbo", name="Users",
        columns=[Column(name="Id", data_type="INT", nullable=False)],
        constraints=[Constraint(type=ConstraintType.PRIMARY_KEY, name="PK_Users",
                                columns=["Id"], clustered=True)],
    )
    out = write_table(t, tmp_path, source_path=Path("Users.sql"), parsed_at="2026-05-03T10:00:00Z")
    text = out.read_text()
    assert text.startswith("# Table: dbo.Users")
    assert "# Source: Users.sql" in text
    assert "# Parsed: 2026-05-03T10:00:00Z" in text
    parsed = tomllib.loads(text)
    assert parsed["table"]["name"] == "Users"
    assert parsed["table"]["columns"][0]["name"] == "Id"
    assert parsed["table"]["constraints"][0]["type"] == "primary_key"
```

- [ ] **Step 4: Implement using tomlkit**

```python
import tomlkit
from tomlkit import comment, document, nl, aot, inline_table
from pathlib import Path
from tsql_util.schema import TableDescription, ConstraintType

def write_table(t: TableDescription, out_dir: Path, source_path: Path, parsed_at: str) -> Path:
    doc = document()
    doc.add(comment(f"Table: {t.schema}.{t.name}"))
    doc.add(comment(f"Source: {source_path}"))
    doc.add(comment(f"Parsed: {parsed_at}"))
    doc.add(nl())

    table_tbl = tomlkit.table()
    table_tbl["schema"] = t.schema
    table_tbl["name"] = t.name

    cols = aot()
    for c in t.columns:
        col = tomlkit.table()
        col["name"] = c.name
        col["data_type"] = c.data_type
        col["nullable"] = c.nullable
        if c.default is not None:
            col["default"] = c.default
        if c.identity is not None:
            it = inline_table()
            it["seed"] = c.identity.seed
            it["increment"] = c.identity.increment
            col["identity"] = it
        cols.append(col)
    table_tbl["columns"] = cols

    cons = aot()
    for k in t.constraints:
        ct = tomlkit.table()
        ct["type"] = k.type.value
        ct["name"] = k.name
        ct["columns"] = list(k.columns)
        if k.clustered is not None:
            ct["clustered"] = k.clustered
        if k.fk is not None:
            ct["ref_schema"] = k.fk.ref_schema
            ct["ref_table"] = k.fk.ref_table
            ct["ref_columns"] = list(k.fk.ref_columns)
            ct["on_delete"] = k.fk.on_delete
            ct["on_update"] = k.fk.on_update
        cons.append(ct)
    table_tbl["constraints"] = cons

    doc["table"] = table_tbl

    deps = tomlkit.table()
    deps["references"] = list(t.dependencies_references)
    doc["dependencies"] = deps

    target = out_dir / "tables" / f"{t.schema}.{t.name}.toml"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(tomlkit.dumps(doc), encoding="utf-8")
    return target
```

`src/tsql_util/describe/layout.py`: pure path helpers — `tables_dir(root)`, `views_dir(root)`, etc., and `path_for(obj, root)` dispatch.

Add analogous `write_view`, `write_procedure`, `write_function`, `write_index`, `write_type`, `write_synonym`, `write_meta` — same pattern, body-preserving objects use `tomlkit.string(body, multiline=True)` for the `body` field.

- [ ] **Step 5: Commit** `feat(describe): tomlkit writer with header comments per object type`

---

### Task 1.11: TOML reader (round-trip)

**Files:**
- Create: `src/tsql_util/describe/reader.py`
- Create: `tests/describe/test_round_trip.py`

- [ ] **Step 1: Failing round-trip test**

```python
def test_table_round_trip(tmp_path):
    original = TableDescription(...)  # same as Task 1.10
    write_table(original, tmp_path, source_path=Path("x.sql"), parsed_at="2026-05-03T10:00:00Z")
    reread = read_table(tmp_path / "tables" / "dbo.Users.toml")
    assert reread == original
```

- [ ] **Step 4: Implement** using `tomllib` for read (stdlib, fast).

- [ ] **Step 5: Commit** `feat(describe): toml reader with full round-trip parity`

---

### Task 1.12: Wire `parse` CLI command end-to-end

**Files:**
- Modify: `src/tsql_util/cli.py`
- Create: `tests/cli/test_parse_command.py`

- [ ] **Step 1: End-to-end CLI test using a fixtures dir**

```python
def test_parse_users_fixtures_produces_meta_and_table(tmp_path):
    result = runner.invoke(app, ["parse", "tests/fixtures/ddl", "-o", str(tmp_path), "--db-name", "TestDb"])
    assert result.exit_code == 0
    assert (tmp_path / "meta.toml").exists()
    assert (tmp_path / "tables" / "dbo.Users.toml").exists()
    assert (tmp_path / "views" / "dbo.ActiveUsers.toml").exists()
    assert (tmp_path / "procedures" / "dbo.GetUserById.toml").exists()
    meta_text = (tmp_path / "meta.toml").read_text()
    assert 'source = "parse"' in meta_text
```

- [ ] **Step 4: Implement** `parse` to: discover .sql, parse each via the right parser (dispatch on first `CREATE X`), build dep graph (mostly used in P2/P3 — here just feeds `dependencies_references`), write all TOML files. Show a `rich` progress bar over file count.

- [ ] **Step 5: Commit** `feat(cli): parse command end-to-end (sql dir → toml dir)`

---

### Task 1.13: Documentation — description schema reference

**Files:**
- Create: `docs/description-schema.md`

Single human-readable reference for the TOML shape per object type, with examples copied from `tests/fixtures/desc/`. No code changes.

Commit: `docs: add description schema reference`

---

# Phase 2 — Migration / Diff (P2, stateless)

### Task 2.1: Description-set loader

**Files:**
- Create: `src/tsql_util/diff/loader.py`
- Create: `tests/diff/test_loader.py`

Walks a description directory and returns a `DescriptionSet` (plain dataclass holding `meta`, `tables: dict[str, TableDescription]`, `views: dict[...]`, etc.). Two-line test verifies it loads the P1 output.

Commit: `feat(diff): description set loader`

---

### Task 2.2: Table column-level diff

**Files:**
- Create: `src/tsql_util/diff/table_diff.py`
- Create: `tests/diff/test_table_diff.py`

- [ ] **Step 1: Failing test**

```python
from tsql_util.diff.table_diff import diff_tables, ColumnAdded, ColumnDropped, ColumnAltered

def test_added_column_detected():
    a = TableDescription(schema="dbo", name="Users",
        columns=[Column(name="Id", data_type="INT", nullable=False)])
    b = TableDescription(schema="dbo", name="Users",
        columns=[Column(name="Id", data_type="INT", nullable=False),
                 Column(name="Email", data_type="NVARCHAR(255)", nullable=False)])
    changes = diff_tables(a, b)
    assert any(isinstance(c, ColumnAdded) and c.column.name == "Email" for c in changes)

def test_data_type_change_detected():
    a = TableDescription(schema="dbo", name="Users",
        columns=[Column(name="Email", data_type="VARCHAR(50)", nullable=False)])
    b = TableDescription(schema="dbo", name="Users",
        columns=[Column(name="Email", data_type="NVARCHAR(255)", nullable=False)])
    changes = diff_tables(a, b)
    assert any(isinstance(c, ColumnAltered) and c.before.data_type != c.after.data_type for c in changes)
```

- [ ] **Step 4: Implement** as a list of typed change records (`ColumnAdded`, `ColumnDropped`, `ColumnAltered`, `ConstraintAdded`, `ConstraintDropped`). Pure data; no SQL emission yet.

- [ ] **Step 5: Commit** `feat(diff): table-level column and constraint change detection`

---

### Task 2.3: Object-level diff (whole-replace) for views/funcs/procs/synonyms/types

**Files:**
- Create: `src/tsql_util/diff/object_diff.py`
- Create: `tests/diff/test_object_diff.py`

For body-preserving objects, equality is by normalized body string (strip + collapse whitespace). Output: `ObjectAdded`, `ObjectDropped`, `ObjectReplaced`. T-SQL stored procs / functions cannot be safely ALTERed by partial diff — emit full DROP + CREATE on any change.

Commit: `feat(diff): whole-replace diff for body-preserving objects`

---

### Task 2.4: Index diff

Files: `src/tsql_util/diff/index_diff.py`, `tests/diff/test_index_diff.py`. Indexes are dropped + recreated on any column / filter change (no in-place ALTER for index column changes in T-SQL).

Commit: `feat(diff): index drop+recreate diff`

---

### Task 2.5: SQL emitter — ordered ALTER/CREATE/DROP

**Files:**
- Create: `src/tsql_util/diff/sql_emitter.py`
- Create: `tests/diff/test_sql_emitter.py`

- [ ] **Step 1: Failing test**

```python
def test_emit_added_column_alter_table():
    changes = [ColumnAdded(table=Identifier("dbo", "Users"),
                           column=Column(name="Email", data_type="NVARCHAR(255)", nullable=False))]
    sql = emit_sql(changes)
    assert "ALTER TABLE [dbo].[Users] ADD [Email] NVARCHAR(255) NOT NULL" in sql

def test_emit_drop_then_create_for_replaced_view():
    ...
```

- [ ] **Step 4: Implement** — for each change type produce the SQL fragment, ordered as: drops (reverse dep order) → table column ALTERs → creates (forward dep order) → constraints (foreign keys last).

- [ ] **Step 5: Commit** `feat(diff): sql emitter with dep-ordered alter/create/drop`

---

### Task 2.6: Wire `diff` CLI command

**Files:**
- Modify: `src/tsql_util/cli.py`
- Create: `tests/cli/test_diff_command.py`

End-to-end: `tsql-util diff <desc-a> <desc-b> -o migration.sql`. Test verifies a column added between two description dirs produces an ALTER TABLE in the output.

Commit: `feat(cli): diff command end-to-end`

---

# Phase 3 — Backup & Restore (P3, deferred until Docker MS SQL is ready)

> **Engineer note:** P3 tasks should NOT be merged until the user provides `.env` and a working Docker MS SQL 2017 image. Until then, write integration tests as `pytest.mark.integration` and skip in CI. Unit-testable modules (DDL extractor logic, CSV writer formatting) should still be written and tested with mocks/fixtures.

### Task 3.1: Connection module

**Files:**
- Create: `src/tsql_util/backup/connector.py`
- Create: `.env.example`
- Create: `tests/backup/test_connector.py` (integration, marked, skipped without env)

Add `pyodbc` dep: `uv add pyodbc`. Read `MSSQL_SERVER`, `MSSQL_DATABASE`, `MSSQL_USER`, `MSSQL_PASSWORD`, `MSSQL_DRIVER` from env. Provide a `connect()` context manager.

Commit: `feat(backup): pyodbc connection factory + .env scaffolding`

---

### Task 3.2: DDL extractor

**Files:**
- Create: `src/tsql_util/backup/ddl_extractor.py`
- Create: `tests/backup/test_ddl_extractor.py` (integration)

Queries `sys.schemas`, `sys.tables`, `sys.columns`, `sys.indexes`, `sys.foreign_keys`, `sys.types`, `sys.synonyms`, `sys.objects` filtered by type IN ('V','P','FN','IF','TF') for view/proc/func, plus `sys.sql_modules.definition` for body. Builds the same schema dataclasses as P1 parsers — so it shares the writer from Task 1.10.

Commit: `feat(backup): ddl extractor querying sys.* views`

---

### Task 3.3: Data dumper to CSV with progress bar

**Files:**
- Create: `src/tsql_util/backup/data_dumper.py`
- Create: `tests/backup/test_data_dumper.py` (unit-tested with sqlite shim or mock cursor)

Per-table: `SELECT COUNT(*) FROM <t>` for total, then stream rows, write `<schema>.<table>.csv` under `<desc-dir>/data/`. Use `rich.progress.Progress` with two columns: per-table progress + overall progress across N tables. Handle:
- `varbinary` / `image` → base64 encode
- `xml` → embed as text
- `datetime2` → ISO 8601
- NULL → empty cell with sentinel marker; document in `docs/description-schema.md`.

Commit: `feat(backup): csv data dumper with rich progress bar`

---

### Task 3.4: Wire `backup` CLI command

Files: `src/tsql_util/cli.py`, `tests/cli/test_backup_command.py` (integration).
Combines connector + DDL extractor + writer (from P1) + data dumper into the `backup` subcommand. Output dir layout matches P1's `parse` output, plus a `data/` subdir.

Commit: `feat(cli): backup command end-to-end`

---

### Task 3.5: Restore module + CLI

**Files:**
- Create: `src/tsql_util/restore/runner.py`
- Modify: `src/tsql_util/cli.py`
- Create: `tests/restore/test_runner.py` (integration)

Reads description set, builds dep graph (Task 1.9), executes CREATE statements in topological order. Data restore: reads `data/<schema>.<table>.csv`, uses `pyodbc` `executemany` with `IDENTITY_INSERT` ON/OFF. Wraps each object in transaction; on failure logs and continues per-object (configurable `--strict`).

Commit: `feat(restore): runner that recreates objects and reloads csv data`

---

# Phase 4 — Generate (P4, template engine)

### Task 4.1: Render context builder

**Files:**
- Create: `src/tsql_util/generate/context.py`
- Create: `tests/generate/test_context.py`

Converts `DescriptionSet` (loaded by Task 2.1) into a plain-dict tree suitable for Jinja:
```python
{
  "meta": {...},
  "tables": [ {"schema": "dbo", "name": "Users", "columns": [...], "constraints": [...]}, ... ],
  "views": [...], "procedures": [...], ...
}
```
Test asserts the dict shape and that all object types are accessible.

Commit: `feat(generate): description-to-context conversion`

---

### Task 4.2: Jinja2 renderer

**Files:**
- Create: `src/tsql_util/generate/renderer.py`
- Create: `tests/fixtures/templates/markdown_doc/`
- Create: `tests/fixtures/templates/markdown_doc/tables.md.j2`
- Create: `tests/generate/test_renderer.py`

Template directory convention: each `.j2` file under the template root produces an output file; the file path inside the template dir is preserved (e.g. `dao/{{table.name}}.cs.j2`). Custom filters: `pascal_case`, `snake_case`, `csharp_type(t)` (maps T-SQL types → C# types), `python_type(t)` (→ Python annotations).

Sample template `tables.md.j2`:
```jinja
# Schema: {{ meta.database.name }}

{% for t in tables %}
## {{ t.schema }}.{{ t.name }}
| Column | Type | Nullable |
|---|---|---|
{% for c in t.columns %}| {{ c.name }} | {{ c.data_type }} | {{ "yes" if c.nullable else "no" }} |
{% endfor %}
{% endfor %}
```

Test: render with a small description set, assert key rows appear in output.

Commit: `feat(generate): jinja2 renderer with type-mapping filters`

---

### Task 4.3: `init-template` command

**Files:**
- Create: `src/tsql_util/generate/init_template.py`
- Modify: `src/tsql_util/cli.py`
- Create: `src/tsql_util/generate/_starter/` (resources packaged with the lib)
- Create: `tests/cli/test_init_template.py`

Scaffolds a starter template directory containing:
- `README.md` — explains the available context (`meta`, `tables`, `views`, `procedures`, `functions`, `types`, `synonyms`, `indexes`) and listed filters
- `tables.md.j2` — minimal example (schema doc)
- `dao/{{ table.name }}.py.j2` — minimal Python dataclass per table

Test: `tsql-util init-template -o tmp_path` creates the expected files.

Commit: `feat(cli): init-template command scaffolds starter Jinja templates`

---

### Task 4.4: Wire `generate` CLI end-to-end

Files: `src/tsql_util/cli.py`, `tests/cli/test_generate_command.py`.
Loads description set → builds context → discovers all `*.j2` files under `--template` → renders each to `-o <output>`, preserving sub-paths and per-object iteration (when path contains `{{ table.name }}` or `{{ view.name }}` etc., generate one output per matching object).

Commit: `feat(cli): generate command end-to-end`

---

### Task 4.5: Built-in example templates (docs)

**Files:**
- Create: `docs/templates/csharp_dao/`
- Create: `docs/templates/python_dataclass/`
- Create: `docs/templates/markdown_schema/`

Three reference templates the user can copy. Documentation only; no code changes. Each includes a README explaining usage:
```bash
tsql-util generate ./desc --template docs/templates/python_dataclass -o ./out
```

Commit: `docs: add csharp_dao, python_dataclass, markdown_schema example templates`

---

# Verification

End-to-end smoke (run after each phase completes):

**P1 (Parse):**
```bash
uv run tsql-util parse tests/fixtures/ddl -o /tmp/desc --db-name TestDb
ls /tmp/desc/{tables,views,procedures,functions,indexes,types,synonyms}/
cat /tmp/desc/meta.toml          # expect source = "parse"
cat /tmp/desc/tables/dbo.Users.toml
```
Expect: header comments, all columns/constraints, deps populated.

**P2 (Diff):**
```bash
cp -r /tmp/desc /tmp/desc-b
# manually edit /tmp/desc-b/tables/dbo.Users.toml, e.g. drop the Email column
uv run tsql-util diff /tmp/desc /tmp/desc-b -o /tmp/migration.sql
cat /tmp/migration.sql           # expect ALTER TABLE ... DROP COLUMN [Email]
```

**P3 (Backup, requires Docker MS SQL .env):**
```bash
cp .env.example .env             # fill MSSQL_* vars
uv run tsql-util backup -o /tmp/backup
ls /tmp/backup/data/             # expect <schema>.<table>.csv files
```

**P4 (Generate):**
```bash
uv run tsql-util init-template -o /tmp/starter-tpl
uv run tsql-util generate /tmp/desc --template /tmp/starter-tpl -o /tmp/out
ls /tmp/out                       # expect rendered files matching template structure
```

**Full test suite:**
```bash
uv run pytest -v --cov=tsql_util --cov-report=term-missing
uv run ruff check .
uv run ruff format --check .
```
Expect: all unit tests pass (integration tests skipped without `.env`); coverage > 80% on `src/tsql_util/`.

---

# Appendix A — Stateful Migration Workflow (future, informational)

The user is using stateless migrations now (manual management). If the team later adopts stateful tracking, the design would extend like this:

**Schema-version table** (provisioned once per DB):
```sql
CREATE TABLE dbo.__tsql_util_history (
    version       INT IDENTITY(1,1) PRIMARY KEY,
    description   NVARCHAR(255) NOT NULL,
    sql_hash      CHAR(64) NOT NULL,         -- sha256 of the migration script
    applied_at    DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
    applied_by    NVARCHAR(128) NOT NULL DEFAULT SUSER_SNAME(),
    description_snapshot_path NVARCHAR(512) NULL  -- pointer to the desc dir that produced this
);
```

**New CLI commands:**
- `tsql-util migrate apply <migrations-dir>` — runs every `*.sql` in version order whose hash isn't in `__tsql_util_history`, recording each on success. Wraps each script in a transaction.
- `tsql-util migrate status` — prints applied vs pending list.
- `tsql-util migrate gen --from <desc-current> --to <desc-target>` — variant of `diff` that emits a versioned, numbered file (`V0042__add_email_column.sql`) into a migrations dir.

**Workflow shift:** instead of producing a single `migration.sql` from a diff, you produce a **numbered, immutable** migration that the tool tracks. The description directory becomes the *target state*; migrations are the audit trail of how you got there. Two consequences:

1. The `diff` command stays useful as a **drafting** tool — engineer reviews and edits the generated SQL before saving as `V<n>__<desc>.sql`.
2. The `__tsql_util_history` table needs to be excluded from `parse`/`backup` (filter out the system table by name).

**Why we are NOT building this now:** the user's team manages migrations manually. Adding state-tracking duplicates effort and creates a second source of truth (DB table vs. their manual process). Stateless diff is a pure tool — it produces text, the user owns what to do with it. If the team's process matures, this appendix becomes a follow-on plan.

---

## Self-Review Notes

- **Spec coverage:** all five capabilities from README mapped to tasks (Parse → Phase 1; Migration → Phase 2; Backup → Phase 3 backup; Restore → Task 3.5; Generate → Phase 4). "Init-template" addressed in Task 4.3. Progress bar (req. from clarification round) addressed in Task 3.3. `backup_time` in description meta addressed in Task 1.8. Stateful-workflow appendix addressed.
- **Placeholders:** none. Each TDD task includes the test code, the implementation sketch, and the exact commit message. P3 integration tests are intentionally marked-and-skipped pending the user's Docker image — this is an environmental dependency, not a placeholder.
- **Type consistency:** `TableDescription`, `ViewDescription`, `Constraint`, `ConstraintType`, `Column`, `Identity`, `ForeignKeyRef`, `Identifier`, `IndexDescription`, `IndexColumn`, `DatabaseMeta`, `ToolMeta` are defined in Task 1.3 and referenced consistently afterwards. The `dependencies_references: list[str]` field is named identically across all schema dataclasses and is consumed by `build_dependency_graph` in Task 1.9.
