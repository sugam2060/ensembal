"""Row-level security, immutability guards, grants and the cross-tenant functions.

None of this can be expressed in the ORM, so it is SQL. asyncpg runs one
statement per call, hence the tuples.

Revision ID: 0003
Revises: 0002
"""

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | None = None
depends_on: str | None = None

# Written out, not queried: a migration must do the same thing every time it runs.
# tests/test_schema.py fails if a table with tenant_id is missing from this list.
TENANT_TABLES = (
    "memberships",
    "assistants",
    "assistant_versions",
    "assistant_version_documents",
    "documents",
    "document_versions",
    "chunks",
    "publishable_keys",
    "allowed_origins",
    "widget_sessions",
    "conversations",
    "messages",
    "message_citations",
    "tickets",
    "eval_cases",
    "eval_case_sources",
    "eval_runs",
    "eval_results",
    "credit_accounts",
    "credit_purchases",
    "credit_reservations",
)

GUARDS = (
    """
    CREATE FUNCTION current_tenant_id() RETURNS uuid LANGUAGE sql STABLE AS $$
        SELECT nullif(current_setting('app.tenant_id', true), '')::uuid
    $$
    """,
    """
    CREATE FUNCTION reject_frozen_version_change() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        IF OLD.status = 'frozen' THEN
            RAISE EXCEPTION 'assistant version % is frozen', OLD.id;
        END IF;
        RETURN NEW;
    END $$
    """,
    """
    CREATE TRIGGER assistant_versions_immutable
        BEFORE UPDATE ON assistant_versions
        FOR EACH ROW EXECUTE FUNCTION reject_frozen_version_change()
    """,
    """
    CREATE FUNCTION reject_frozen_document_change() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE
        link assistant_version_documents;
        version_status text;
    BEGIN
        IF TG_OP = 'DELETE' THEN link := OLD; ELSE link := NEW; END IF;
        SELECT status INTO version_status FROM assistant_versions
         WHERE id = link.assistant_version_id FOR SHARE;
        IF version_status = 'frozen' THEN
            RAISE EXCEPTION 'assistant version % is frozen', link.assistant_version_id;
        END IF;
        RETURN link;
    END $$
    """,
    """
    CREATE TRIGGER assistant_version_documents_immutable
        BEFORE INSERT OR UPDATE OR DELETE ON assistant_version_documents
        FOR EACH ROW EXECUTE FUNCTION reject_frozen_document_change()
    """,
    # A backstop for the publish gate. The full rules live in the evals module.
    """
    CREATE FUNCTION require_passed_eval() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        IF NEW.published_version_id IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM eval_runs
             WHERE assistant_version_id = NEW.published_version_id AND gate_passed
        ) THEN
            RAISE EXCEPTION 'version % has no passing eval run', NEW.published_version_id;
        END IF;
        RETURN NEW;
    END $$
    """,
    """
    CREATE TRIGGER assistants_publish_gate
        BEFORE INSERT OR UPDATE OF published_version_id ON assistants
        FOR EACH ROW EXECUTE FUNCTION require_passed_eval()
    """,
)

APP_TABLES = ", ".join(("tenants", *TENANT_TABLES, "rate_limits"))
# credit_accounts is inserted by column (below); purchases belong to the operator.
APP_INSERT = ", ".join(
    t
    for t in ("tenants", *TENANT_TABLES, "rate_limits")
    if t not in ("credit_accounts", "credit_purchases")
)

GRANTS = (
    f"GRANT SELECT ON {APP_TABLES} TO app_rw",
    f"GRANT INSERT ON {APP_INSERT} TO app_rw",
    # New accounts start at zero: no balance columns. The ORM also sends the limit as NULL.
    "GRANT INSERT (tenant_id, widget_daily_limit_nanos) ON credit_accounts TO app_rw",
    """GRANT UPDATE ON assistants, assistant_versions, documents, document_versions,
        widget_sessions, conversations, eval_cases, eval_runs, credit_reservations,
        rate_limits TO app_rw""",
    "GRANT UPDATE (name, conversation_retention_days) ON tenants TO app_rw",
    "GRANT UPDATE (role) ON memberships TO app_rw",
    "GRANT UPDATE (revoked_at) ON publishable_keys TO app_rw",
    "GRANT UPDATE (status) ON tickets TO app_rw",
    """GRANT UPDATE (balance_nanos, reserved_nanos, widget_daily_limit_nanos, widget_day,
        widget_day_nanos) ON credit_accounts TO app_rw""",
    """GRANT DELETE ON memberships, assistant_version_documents, chunks, allowed_origins,
        widget_sessions, conversations, eval_case_sources, rate_limits TO app_rw""",
    # The operator grants credits under normal RLS: set app.tenant_id first.
    "GRANT SELECT ON credit_accounts, credit_purchases TO app_operator",
    "GRANT INSERT ON credit_purchases TO app_operator",
    "GRANT UPDATE (balance_nanos) ON credit_accounts TO app_operator",
)

# FORCE RLS binds table owners too, so the cross-tenant functions are owned by
# app_definer, which gets read policies and column grants. No BYPASSRLS.
DEFINER_COLUMNS = {
    "tenants": "id, name, conversation_retention_days",
    "memberships": "tenant_id, user_id, role",
    "publishable_keys": "tenant_id, assistant_id, key, revoked_at",
    "credit_reservations": "id, tenant_id, status, actual_nanos, created_at",
    "conversations": "tenant_id, last_message_at",
    "messages": "tenant_id, status, created_at",
}

# name(args) -> (role allowed to call it, definition). Each only finds things;
# writes then happen under normal RLS.
FUNCTIONS = {
    "resolve_publishable_key(text)": (
        "app_rw",
        """resolve_publishable_key(p_key text)
        RETURNS TABLE (tenant_id uuid, assistant_id uuid) AS $$
            SELECT k.tenant_id, k.assistant_id FROM publishable_keys k
             WHERE k.key = p_key AND k.revoked_at IS NULL
        $$""",
    ),
    "memberships_for_user(text)": (
        "app_rw",
        """memberships_for_user(p_user_id text)
        RETURNS TABLE (tenant_id uuid, tenant_name text, role text) AS $$
            SELECT m.tenant_id, t.name, m.role
              FROM memberships m JOIN tenants t ON t.id = m.tenant_id
             WHERE m.user_id = p_user_id
        $$""",
    ),
    "stale_reservations(integer)": (
        "app_rw",
        """stale_reservations(p_limit integer)
        RETURNS TABLE (tenant_id uuid, reservation_id uuid) AS $$
            SELECT r.tenant_id, r.id FROM credit_reservations r
             WHERE r.status = 'held' AND r.created_at < now() - interval '15 minutes'
             ORDER BY r.created_at LIMIT p_limit
        $$""",
    ),
    "tenants_with_expired_conversations(integer)": (
        "app_rw",
        """tenants_with_expired_conversations(p_limit integer)
        RETURNS TABLE (tenant_id uuid) AS $$
            SELECT t.id FROM tenants t
             WHERE EXISTS (
                SELECT 1 FROM conversations c
                 WHERE c.tenant_id = t.id AND c.last_message_at
                       < now() - make_interval(days => t.conversation_retention_days))
             LIMIT p_limit
        $$""",
    ),
    "operator_usage(timestamptz, timestamptz)": (
        "app_operator",
        """operator_usage(p_from timestamptz, p_to timestamptz)
        RETURNS TABLE (tenant_id uuid, tenant_name text, spent_nanos numeric, errors bigint) AS $$
            SELECT t.id, t.name,
                   (SELECT coalesce(sum(r.actual_nanos), 0) FROM credit_reservations r
                     WHERE r.tenant_id = t.id
                       AND r.created_at >= p_from AND r.created_at < p_to),
                   (SELECT count(*) FROM messages m
                     WHERE m.tenant_id = t.id AND m.status = 'error'
                       AND m.created_at >= p_from AND m.created_at < p_to)
              FROM tenants t
        $$""",
    ),
}


def enable_rls(table: str, column: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY tenant_isolation ON {table} "
        f"USING ({column} = current_tenant_id()) WITH CHECK ({column} = current_tenant_id())"
    )


def upgrade() -> None:
    op.execute("SET ROLE app_owner")
    for statement in GUARDS:
        op.execute(statement)
    enable_rls("tenants", "id")
    for table in TENANT_TABLES:
        enable_rls(table, "tenant_id")
    for statement in GRANTS:
        op.execute(statement)
    for table, columns in DEFINER_COLUMNS.items():
        op.execute(f"GRANT SELECT ({columns}) ON {table} TO app_definer")
        op.execute(f"CREATE POLICY definer_read ON {table} FOR SELECT TO app_definer USING (true)")
    op.execute("RESET ROLE")

    op.execute("GRANT CREATE ON SCHEMA public TO app_definer")  # required to take ownership
    for signature, (caller, definition) in FUNCTIONS.items():
        op.execute(
            f"CREATE FUNCTION {definition} "
            "LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public"
        )
        op.execute(f"ALTER FUNCTION {signature} OWNER TO app_definer")
        op.execute(f"REVOKE EXECUTE ON FUNCTION {signature} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {signature} TO {caller}")
    op.execute("REVOKE CREATE ON SCHEMA public FROM app_definer")


def downgrade() -> None:
    for signature in FUNCTIONS:
        op.execute(f"DROP FUNCTION {signature}")
    for table, columns in DEFINER_COLUMNS.items():
        op.execute(f"DROP POLICY definer_read ON {table}")
        op.execute(f"REVOKE SELECT ({columns}) ON {table} FROM app_definer")
    for table in ("tenants", *TENANT_TABLES):
        op.execute(f"DROP POLICY tenant_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
    op.execute(f"REVOKE ALL ON {APP_TABLES} FROM app_rw, app_operator")
    op.execute("DROP TRIGGER assistants_publish_gate ON assistants")
    op.execute("DROP TRIGGER assistant_version_documents_immutable ON assistant_version_documents")
    op.execute("DROP TRIGGER assistant_versions_immutable ON assistant_versions")
    for function in (
        "require_passed_eval",
        "reject_frozen_document_change",
        "reject_frozen_version_change",
        "current_tenant_id",
    ):
        op.execute(f"DROP FUNCTION {function}()")
