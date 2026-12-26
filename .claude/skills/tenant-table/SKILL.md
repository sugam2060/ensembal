---
name: tenant-table
description: Use when creating or changing a database table, Alembic migration, RLS policy, SECURITY DEFINER function, or a query on tenant-owned data.
---

# Tenant-owned tables

Spec: handoff sections 3.3 and 4. Declare the table in `apps/api/src/database/schema/`, autogenerate a migration, then add the SQL below to it by hand. Extend `tests/test_schema.py`, which currently reads the list in migration 0003, to cover the new migration.

A tenant-owned table needs all of this **in the same migration**:

```sql
ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE documents FORCE ROW LEVEL SECURITY;

CREATE POLICY tenant_isolation ON documents
    USING (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid)
    WITH CHECK (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid);
```

- `tenant_id uuid NOT NULL`, indexed, usually as the leading column.
- Grant the app role only what it uses. It never owns tables and has no `BYPASSRLS`.
- A foreign key check ignores RLS, so reference parents with `(tenant_id, parent_id)` to stop cross-tenant links.
- Set the tenant inside the transaction: `SELECT set_config('app.tenant_id', :tenant_id, true)`. Never session-level.

Work that must cross tenants (key lookup, stale holds, retention, operator tasks) gets its own narrow `SECURITY DEFINER` function with `SET search_path`, `EXECUTE` revoked from `PUBLIC`, and only the columns it needs returned. Never a general bypass.

Done when the RLS coverage test passes and a test shows tenant A cannot read or write tenant B's rows.
