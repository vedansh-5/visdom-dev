---
name: add-migration
description: Use when changing a model in gateway/app/models.py, adding or removing a column or table, or when the gateway-migrations CI job fails with drift.
---

# Adding a migration

1. Change the model in `gateway/app/models.py`.
2. From `gateway/`, against a local Postgres with the schema at head:
   `alembic revision --autogenerate -m "<what changed, in plain words>"`.
3. Read the generated file in `gateway/alembic/versions/`. Autogenerate misses
   renames (it drops and adds), server defaults and data fixes. Write those by
   hand.
4. Fill in `downgrade()` so it really undoes `upgrade()`. CI runs
   `alembic downgrade base` then `alembic upgrade head`.
5. Run `alembic upgrade head` and `python scripts/check_migration_drift.py`.
   It must print no differences.

## Removing a column or table

Do it in two releases (expand, then contract):

- First release: stop using it in code, keep it declared in the model, and
  make it nullable if new rows will not fill it. The drift check fails if the
  model stops declaring a column the database still has.
- A later release: drop it in a new migration and remove it from the model in
  the same change.

## Existing rows

A new non-null column needs a `server_default` or a backfill in the migration.
Limits and plans are data: change them in the migration (see
`a8c4e17b3d92_plan_storage_limit.py` for the pattern) and in
`DEFAULT_PLANS` in `gateway/app/billing.py`.
