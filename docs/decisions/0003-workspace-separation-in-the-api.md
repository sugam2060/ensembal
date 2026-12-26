# Workspace separation is enforced in FastAPI, account separation in Postgres

**Choice:** one permission dependency (`auth/dependencies.py`) guards every `/v1` route. Composite foreign keys stop rows linking across workspaces. Forced RLS separates accounts.

**Why:** simple to explain and test. A test fails if a `/v1` route is missing from the role matrix.

**Rejected:** a second RLS layer per workspace. Messages, chunks and results would each need `assistant_id` or a join in every policy.

**Cost:** a query that forgets `assistant_id` could leak between workspaces of one account. Queries in workspace routes must filter by it.
