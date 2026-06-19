# Task B — Prisma type mapping

## Objective

Implement `map_type(data_type) -> tuple[str, str | None]` translating a T-SQL column
type string into a `(prisma_scalar, native_attr)` pair per the spec §6 table. Reuse the
base-type extraction precedent from `generate/renderer.py::_base_type`. Spec §6.

---

## Target Files

### Create

- src/tsql_util/prisma/type_map.py
- tests/prisma/test_type_map.py
- tests/prisma/__init__.py (if test discovery needs it; match existing tests dirs)

---

## Required Public APIs

```python
def map_type(data_type: str) -> tuple[str, str | None]:
    """Return (prisma_scalar, native_attr_or_None) for a T-SQL type string."""
```

---

## Required Behaviors (from §6 — implement EVERY row)

- Lowercase the base type for lookup; preserve precision/length args verbatim inside
  the native attribute (e.g. `decimal(10,2)` -> `("Decimal", "@db.Decimal(10,2)")`,
  `nvarchar(255)` -> `("String", "@db.NVarChar(255)")`).
- `int`, `int identity` -> `("Int", None)`.
- `bigint` -> `("BigInt", None)`.
- `smallint` -> `("Int", "@db.SmallInt")`; `tinyint` -> `("Int", "@db.TinyInt")`.
- `bit` -> `("Boolean", None)`.
- `decimal(p,s)`/`numeric(p,s)` -> `("Decimal", "@db.Decimal(p,s)")`.
- `money` -> `("Decimal", "@db.Money")`; `smallmoney` -> `("Decimal", "@db.SmallMoney")`.
- `float` -> `("Float", None)`; `real` -> `("Float", "@db.Real")`.
- `char(n)`/`nchar(n)` -> `("String", "@db.Char(n)" / "@db.NChar(n)")`.
- `varchar(n)`/`nvarchar(n)` -> `("String", "@db.VarChar(n)" / "@db.NVarChar(n)")`.
- `varchar(max)`/`nvarchar(max)` -> native `@db.VarChar(Max)` / `@db.NVarChar(Max)`
  (note the capital `Max` in Prisma native attr regardless of input casing).
- `text`/`ntext` -> `("String", "@db.Text" / "@db.NText")`.
- `date`->`@db.Date`, `datetime`->`@db.DateTime`, `datetime2`->`@db.DateTime2`,
  `smalldatetime`->`@db.SmallDateTime`, `time`->`@db.Time`,
  `datetimeoffset`->`@db.DateTimeOffset` — all scalar `DateTime`.
- `uniqueidentifier` -> `("String", "@db.UniqueIdentifier")`.
- `binary(n)`/`varbinary(n)` -> `("Bytes", "@db.Binary(n)" / "@db.VarBinary(n)")`.
- `varbinary(max)`/`image` -> `("Bytes", "@db.VarBinary(Max)" / "@db.Image")`.
- `xml` -> `("String", "@db.Xml")`.
- `timestamp`/`rowversion` -> `("Bytes", "@db.Timestamp")`.
- Unknown base type -> `("String", None)`. (The `/// TODO: unmapped type <orig>`
  doc-comment is added by the MAPPER, not here — but `map_type` must signal "unknown"
  by returning `("String", None)` for any unrecognized base type. Decide a clean way
  for the mapper to detect unknown: simplest is the mapper re-checks the base type
  against the known set, OR map_type returns a 3rd signal. Keep map_type's documented
  signature 2-tuple; if you need the unknown flag, expose a helper
  `is_known(data_type) -> bool` in this module too.)

---

## Implementation Constraints

- Reuse `_base_type`-style extraction: `re.split(r"[\s(]", t.strip())[0].lower()`.
- Extract the argument list (the `(...)` portion) with a regex to rebuild native attrs.
- For `max` argument, emit Prisma's `Max` (capital M).
- Keep the type table as a module-level dict where possible (like renderer's dicts).

---

## Steps

- [ ] Create `type_map.py` with `map_type` (and `is_known` if used).
- [ ] Create `tests/prisma/test_type_map.py` covering every §6 row + length/precision
      passthrough + max handling + unknown fallback.
- [ ] Run `uv run pytest -q tests/prisma/test_type_map.py`.
- [ ] Mark TaskB complete in TASKS.md.

---

## Expected Tests

- `int`/`int identity` -> Int/None.
- precision passthrough: `decimal(18,4)`, `numeric(10,0)`.
- length passthrough: `nvarchar(255)`, `char(10)`, `binary(16)`.
- max: `varchar(max)`/`nvarchar(max)`/`varbinary(max)` -> `Max`.
- datetimes, money, uniqueidentifier, bit, bigint, timestamp/rowversion.
- unknown type (e.g. `geography`) -> `("String", None)` and `is_known(...) is False`.

---

## Suggested Commit

```bash
git commit -m "feat(prisma): T-SQL -> Prisma type mapping (type_map.py)"
```
