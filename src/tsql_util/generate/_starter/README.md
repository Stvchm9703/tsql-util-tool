# Starter Templates

These templates are rendered by `tsql-util generate`.

## Context variables

| Key | Type | Description |
|-----|------|-------------|
| `meta` | dict | Database metadata (`meta.database.name`, etc.) |
| `tables` | list[dict] | All parsed tables |
| `views` | list[dict] | All views |
| `procedures` | list[dict] | All stored procedures |
| `functions` | list[dict] | All functions |
| `indexes` | list[dict] | All indexes |
| `synonyms` | list[dict] | All synonyms |
| `types` | list[dict] | All alias/table types |

## Column dict keys

`name`, `data_type`, `nullable`, `default`, `identity`, `computed`, `check`

## Available filters

| Filter | Example |
|--------|---------|
| `csharp_type` | `{{ c.data_type \| csharp_type }}` → `string` |
| `python_type` | `{{ c.data_type \| python_type }}` → `str` |
| `pascal_case` | `{{ "my_table" \| pascal_case }}` → `MyTable` |
| `snake_case` | `{{ "MyTable" \| snake_case }}` → `my_table` |

## Usage

```bash
tsql-util generate ./desc --template ./templates -o ./out
```
