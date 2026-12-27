# Database schema proposal

Status: **implemented and run against Postgres 17.** Tables are SQLModel classes in [database/schema](../../apps/api/src/database/schema/). The [migrations](../../apps/api/src/database/migrations/versions/) create roles (0001), tables (0002), and RLS, triggers, grants and functions (0003), which the ORM cannot express.

## How the tables fit

```
tenants ─┬─ memberships                      (user ids come from Better Auth)
         ├─ assistants ─┬─ assistant_versions ── assistant_version_documents ─┐
         │              ├─ publishable_keys, allowed_origins                  │
         │              ├─ widget_sessions ── conversations ── messages ── message_citations
         │              ├─ tickets                                            │
         │              └─ eval_cases ── eval_runs ── eval_results            │
         ├─ documents ── document_versions ── chunks ◀────────────────────────┘
         └─ credit_accounts, assistant_credits, credit_transfers, credit_purchases, credit_reservations
```

Two tables are not in the handoff list: `eval_case_sources` (expected sources for recall) and `rate_limits` (there is no Redis). `eval_reruns` was added later for running one case again (decision 0021), and `eval_advice` for suggested fixes (decision 0022).

## Decisions to defend

**Tenant isolation**
- Every table with `tenant_id` has forced RLS. `tenants` uses `id`, so the coverage test must include it by name.
- Foreign keys are composite, `(tenant_id, parent_id)`, because foreign key checks ignore RLS.
- Forced RLS also binds table owners, so a `SECURITY DEFINER` function owned by the table owner would see nothing. The five cross-tenant functions belong to `app_definer`, which has read policies and column grants on only what they need. It needs no `BYPASSRLS`, which some managed hosts do not allow.
- Sign-up needs no function: create the tenant id in the app, set `app.tenant_id` to it, then insert.
- The operator uses a separate database role, so the API cannot insert credit grants. It can still update `balance_nanos`, because settling a charge requires it.

**Versions and publishing**
- A draft is frozen when its first eval run starts, so what was tested cannot change. Editing after that creates a new draft.
- Triggers enforce immutability and refuse to publish a version with no passing run. The full gate (20 cases, critical cases, 85%, 5 points) stays in Python, where it is explainable and configurable. The trigger is a backstop against a code path that skips it, not against a compromised API.
- Publishing rechecks the comparison, since the published version or the test cases may have changed since the run.

**Retrieval**
- Deleting a document must also delete its `eval_case_sources` rows, because the quotes are document text.
- `embedding` has no fixed size, so Phase 1 can compare models. An HNSW index, if ever needed, would be a partial index per model.
- Full-text search uses the English configuration. Nepali questions rely on vector search.
- Recall@k counts a case as found when a retrieved chunk contains the stored quote.

**Credits**
The account row holds `balance_nanos` and `allocated_nanos`; `assistant_credits` holds each wallet. The hold is one statement on the wallet, so the row lock serialises parallel requests and they cannot overspend:

```sql
UPDATE assistant_credits
   SET held_nanos = held_nanos + :amount, ...
 WHERE tenant_id = :tenant_id AND assistant_id = :assistant_id
   AND balance_nanos - held_nanos >= :amount
   AND (NOT :widget OR widget_daily_limit_nanos IS NULL OR spent_today + :amount <= widget_daily_limit_nanos)
RETURNING assistant_id;
```

No row returned means refused. Settling locks the reservation and acts only if it is still `held`, so it happens once. It charges the account row, then the wallet, in one transaction. Both places that lock both rows take the account first.

A trigger returns a deleted assistant's credit to the account and refuses the delete while a call is running.

`balance_nanos` has no `CHECK`: if a real cost ever exceeded its hold, the true figure should be recorded, not rejected.

Migration 0006 lets the app update `memberships.name`, so a rename reaches the member lists. It runs under RLS, one tenant at a time.

## Added for accounts and workspaces (migration 0004)

- `assistant_members`, `invitations`, `invitation_assistants`.
- A trigger protects the owner membership; a unique index allows one owner.
- Documents belong to one workspace. `message_citations` and `eval_case_sources` point at documents without `assistant_id`; the code that writes them must stay inside the workspace.
- `find_invitation(token_hash)` is the sixth cross-tenant function.

## Email queue (migration 0007)

- `email_messages` has no `tenant_id`, because sign-up and password emails belong to no account. It has no RLS; instead the app role may read only `id` and `status`, and everything else goes through four functions owned by `app_definer`. Reading a waiting email, recording an attempt and purging are granted to `app_worker` alone, which also holds the only grants on the queue tables. The worker logs in as `worker`, separately from the API.
- `queue_email()` is how both the API and the dashboard send: it stores the message and defers the job in the caller's transaction, so an invitation and its email are saved together or not at all.
- Procrastinate's tables come from a copy of its schema, so an applied migration never changes. Upgrading the library means adding its SQL upgrade scripts as new migrations. `alembic check` ignores `procrastinate_*`.
- See [decision 0006](../decisions/0006-email-queue.md).

## Model catalogue (migration 0009)

- `ai_models` belongs to no account: no `tenant_id`, no RLS, `SELECT` only for the app roles. `assistant_versions.model` references it.
- See [decision 0007](../decisions/0007-model-catalogue.md).

## Product choices for you

I picked a default for each.

1. **Deleting a document the published version uses.** Default: delete the file, chunks and vectors at once, keep an empty record so version history stays intact, warn the admin, and block rollback to versions that used it. The alternative, refusing until a new version is published, can trap a sensitive document behind a failing gate.
2. **A hold left behind by a crash.** Default: charge the full held amount, so we never undercharge. The alternative is to release it, so tenants never pay for our crashes.
3. **Daily limit.** Default: it covers widget traffic only, so abuse cannot block the admin's own eval runs.
4. **Tickets and eval results.** Default: the 30-day deletion covers conversations only. Tickets (which hold an email address) and eval results stay until the assistant is deleted.

## Not covered here

- A job that works on tenant data must carry `tenant_id` and set it before querying. The email jobs hold no tenant data.
- Better Auth creates its tables in the `auth` schema.
- Phase 1 runs for one hardcoded tenant and may use only the documents, chunks and versions tables.
