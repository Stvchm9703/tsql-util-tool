# Data sync: `datasync` command

Syncs system-parameter / user-config table *data* (not schema) between two
snapshot directories, using an **upsert-only** `MERGE` script generated
offline from CSVs. This is separate from `diff` (schema DDL) and from
`backup`/`restore` (full object + data snapshot).

## Usage

```bash
tsql-util datasync SOURCE TARGET -o out.sql -C /path/to/project
```

- `SOURCE` — description/snapshot directory holding the **current** data
  (e.g. the output of `tsql-util backup`).
- `TARGET` — description/snapshot directory holding the **desired** data.
- `-o/--output` — where to write the generated `.sql` script.
- `-C/--project` — project directory containing `migrate.toml` with the
  `[[data_sync.tables]]` entries (default: `.`).

Both `SOURCE` and `TARGET` must contain `data/<schema>.<name>.csv` files for
every configured table (the same CSV format `backup` writes — see
`src/tsql_util/backup/data_dumper.py`), and `TARGET` must additionally
contain the table's description TOML under `tables/` (used for column order,
types, and identity detection).

## Config reference

Add one `[[data_sync.tables]]` entry per table to `migrate.toml`:

```toml
[[data_sync.tables]]
table = "dbo.SystemParameter"
key_columns = ["ParamName"]
```

- `table` — schema-qualified table name (`schema.name`), must match a table
  present in `TARGET`'s description set.
- `key_columns` — **required, non-empty** list of column names used to match
  rows between SOURCE and TARGET. There is no implicit primary-key inference;
  omitting or emptying `key_columns` is an error.

If `[data_sync]` has no `tables` at all, `datasync` exits with code 1.

## Mechanics

For each configured table:

1. Load `data/<schema>.<name>.csv` from both SOURCE and TARGET (header row,
   `__NULL__` sentinel for NULL, base64 text for `bytes`/binary columns —
   identical convention to `backup`'s dumper; see `datasync/csv_loader.py`).
2. Match rows on `key_columns`. Rows that are byte-for-byte identical on both
   sides are skipped — the generated MERGE only touches rows that are new or
   changed in TARGET.
3. Emit one upsert-only `MERGE` per table:

   ```sql
   MERGE [dbo].[SystemParameter] AS tgt
   USING (VALUES
       ('MaxRetries', '5'),
       ('FeatureFlag', NULL)
   ) AS src([ParamName], [ParamValue])
   ON tgt.[ParamName] = src.[ParamName]
   WHEN MATCHED AND (...) THEN
     UPDATE SET tgt.[ParamValue] = src.[ParamValue]
   WHEN NOT MATCHED THEN
     INSERT ([ParamName], [ParamValue])
     VALUES (src.[ParamName], src.[ParamValue])
   ;
   ```

   There is **no** `WHEN NOT MATCHED BY SOURCE` clause — rows present only in
   SOURCE (i.e. not in the TARGET CSV) are left untouched. This is a
   deliberate, permanent design decision, not a TODO: data sync never
   deletes rows.

4. Literal formatting: string values are single-quoted with embedded `'`
   doubled; `__NULL__` becomes `NULL`; binary/`timestamp`/`rowversion`
   columns are rendered as `0x...` hex literals (decoded from the CSV's
   base64 text). All other values are emitted as quoted string literals and
   rely on T-SQL's implicit conversion into the target column type.
5. If the table's key or column list includes an `IDENTITY` column, the
   MERGE is wrapped in `SET IDENTITY_INSERT [schema].[table] ON;` /
   `... OFF;`, each on its own `GO` batch (identity columns can otherwise
   only be inserted, never targeted by an explicit VALUES list).

## Limitations

- **No deletes.** Rows removed from TARGET relative to SOURCE are never
  removed from the live table. If you need row deletion, write it by hand.
- **Explicit keys only.** `key_columns` must be set per table; there is no
  automatic primary-key detection, so misconfiguration surfaces as an error
  rather than silently matching on the wrong (or no) columns.
- **Identity caveat.** `SET IDENTITY_INSERT` can only be `ON` for one table
  per session at a time; if the generated script is later concatenated with
  other identity-insert scripts, they must not overlap.
- **CSV must exist on both sides.** A missing CSV in SOURCE or TARGET for a
  configured table is a hard error (exit 1), not treated as "all rows new."
