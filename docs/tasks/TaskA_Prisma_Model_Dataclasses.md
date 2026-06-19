# Task A — Prisma intermediate AST dataclasses

## Objective

Create the intermediate AST dataclasses used by the mapper (produces them) and the
emitter (consumes them), mirroring how `diff/` separates structural change objects
from `sql_emitter`. Pure data; no logic. Spec §3.

---

## Target Files

### Create

- src/tsql_util/prisma/model.py

(`src/tsql_util/prisma/__init__.py` is owned by Task E — do not create it here, but
the package dir must allow import; Task E adds the package `__init__.py`. To let Tasks
C/D import `model` before E lands, create an empty `src/tsql_util/prisma/__init__.py`
ONLY if it does not already exist, with no contents that would conflict with Task E.)

---

## Required Public APIs

```python
from __future__ import annotations
from dataclasses import dataclass, field

@dataclass
class PrismaField:
    name: str
    db_name: str | None       # original DB name when name was sanitized (drives @map)
    type: str                 # prisma scalar, e.g. "Int", "String"
    optional: bool            # renders trailing "?"
    attrs: list[str] = field(default_factory=list)   # field attrs incl native type, @id, @unique, @default(...)
    doc: str | None = None    # triple-slash doc comment text (without leading ///)

@dataclass
class PrismaModel:
    name: str
    db_name: str | None       # original DB table name when sanitized (drives @@map)
    fields: list[PrismaField] = field(default_factory=list)
    block_attrs: list[str] = field(default_factory=list)  # @@id/@@unique/@@index/@@map/@@schema strings
    schema: str = "dbo"
    is_view: bool = False
    doc: str | None = None     # header doc comment for the block

@dataclass
class PrismaSchema:
    datasource: dict           # provider/url/schemas info (emitter formats it)
    generator: dict            # provider/previewFeatures info
    models: list[PrismaModel] = field(default_factory=list)
    views: list[PrismaModel] = field(default_factory=list)
    schemas: list[str] = field(default_factory=list)   # sorted unique schema names
    emit_views: bool = False
```

---

## Required Behaviors

- Plain dataclasses, all mutable (`@dataclass`), with sensible defaults so the mapper
  can build incrementally.
- `from __future__ import annotations` at top for clean union syntax.
- No imports from other prisma modules (this is the leaf).
- Field ordering of attributes is the emitter's concern; store `attrs` as-is.

---

## Implementation Constraints

- Match the field names in spec §3 exactly: `PrismaSchema(datasource, generator, models, views, schemas, emit_views)`, `PrismaModel(name, db_name, fields, block_attrs, schema, is_view, doc)`, `PrismaField(name, db_name, type, optional, attrs, doc)`.
- No behavior/methods needed.

---

## Steps

- [ ] Create `src/tsql_util/prisma/model.py` with the three dataclasses.
- [ ] Ensure `src/tsql_util/prisma/__init__.py` exists (empty is fine; Task E fills it).
- [ ] Confirm `uv run python -c "from tsql_util.prisma.model import PrismaSchema, PrismaModel, PrismaField"` imports clean.
- [ ] Mark TaskA complete in TASKS.md via task-management skill.

---

## Expected Tests

No dedicated test file; exercised via Task C/D tests.

---

## Suggested Commit

```bash
git commit -m "feat(prisma): intermediate AST dataclasses (model.py)"
```
