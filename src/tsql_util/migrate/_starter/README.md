# migrate project

This directory contains your database migration setup.

## Configuration

`migrate.toml` — non-secret settings (migrations directory, tracking table, etc.).

DB credentials come from `.env` (reuses the same connection variables as `backup`/`restore`).
Do NOT put credentials in `migrate.toml`.

## Migrations directory

`migrations/` holds one `.sql` file per migration, named:

```
<version>_<name>.sql
```

where `<version>` is a UTC timestamp (`YYYYMMDD_HHMMSS`) and `<name>` is a slug.

Each file contains two sections separated by marker comments:

```sql
-- migrate:up
CREATE TABLE dbo.Users (id INT PRIMARY KEY);
GO

-- migrate:down
DROP TABLE dbo.Users;
GO
```

## Schema file

`schema.sql` is applied by `migrate load` to initialise or baseline an existing database.
Fill it with your current schema DDL; leave it empty for a fresh database.

## Workflow

```sh
# Create a new migration scaffold
uv run tsql-util migrate new add_users

# Edit migrations/<version>_add_users.sql, then apply pending migrations
uv run tsql-util migrate up

# Check which migrations have been applied
uv run tsql-util migrate status

# Roll back the most recent migration
uv run tsql-util migrate rollback

# Baseline an existing database against schema.sql
uv run tsql-util migrate load
```
