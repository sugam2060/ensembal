"""Background email: the job queue and the messages it sends.

The queue's tables come from a copy of Procrastinate's schema, so this migration
never changes when the library does. A newer library brings its own SQL scripts,
which become new migrations.

Revision ID: 0007
Revises: 0006
"""

from pathlib import Path

import sqlalchemy as sa
from alembic import context, op
from sqlalchemy.util import await_only

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | None = None
depends_on: str | None = None

PROCRASTINATE_SQL = Path(__file__).parents[1] / "sql" / "procrastinate_3_12_0.sql"

QUEUE_TABLES = (
    "procrastinate_jobs",
    "procrastinate_events",
    "procrastinate_periodic_defers",
    "procrastinate_workers",
)

# The only ways into email_messages. Nobody else can write it or read a body.
FUNCTIONS = {
    "queue_email(text, text, text)": (
        "app_rw, dashboard_auth",
        """queue_email(p_recipient text, p_subject text, p_body text) RETURNS uuid AS $$
        DECLARE
            new_id uuid;
        BEGIN
            INSERT INTO email_messages (recipient, subject, body)
                VALUES (p_recipient, p_subject, p_body)
                RETURNING id INTO new_id;
            -- Same transaction: the job exists exactly when the message does.
            -- It carries only the id, because job arguments are logged.
            PERFORM procrastinate_defer_jobs_v2(ARRAY[ROW(
                'mail', 'mail:send_email', 0, NULL, NULL,
                jsonb_build_object('email_id', new_id), NULL, 'ordered'
            )::procrastinate_job_to_defer_v2]);
            RETURN new_id;
        END
        $$ LANGUAGE plpgsql""",
    ),
    "email_to_send(uuid)": (
        "app_worker",
        """email_to_send(p_id uuid)
        RETURNS TABLE (recipient text, subject text, body text) AS $$
            SELECT m.recipient, m.subject, m.body FROM email_messages m
             WHERE m.id = p_id AND m.status = 'queued'
        $$ LANGUAGE sql STABLE""",
    ),
    "record_email_attempt(uuid, text, text)": (
        "app_worker",
        """record_email_attempt(p_id uuid, p_status text, p_error text) RETURNS void AS $$
            UPDATE email_messages
               SET status = p_status,
                   error = p_error,
                   attempts = attempts + 1,
                   -- The body holds a secret link: keep it only while it is needed.
                   body = CASE WHEN p_status = 'queued' THEN body END,
                   updated_at = now()
             WHERE id = p_id AND status = 'queued'
        $$ LANGUAGE sql""",
    ),
    "purge_emails()": (
        "app_worker",
        """purge_emails() RETURNS void AS $$
            DELETE FROM email_messages WHERE created_at < now() - interval '7 days'
        $$ LANGUAGE sql""",
    ),
}


def run_script(script: str) -> None:
    """Run many statements at once, which a prepared statement cannot do."""
    if context.is_offline_mode():
        context.get_context().impl.static_output(script)
    else:
        connection = op.get_bind().connection.driver_connection
        assert connection is not None
        await_only(connection.execute(script))


def upgrade() -> None:
    # The worker alone reads message bodies, so it is not app_rw. Like the roles in 0001,
    # this one belongs to the whole server and may exist already.
    op.execute(
        """
        DO $$ BEGIN
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'app_worker') THEN
                CREATE ROLE app_worker NOLOGIN;
            END IF;
        END $$
        """
    )
    op.execute("GRANT USAGE ON SCHEMA public TO app_worker")

    op.execute("SET ROLE app_owner")
    op.create_table(
        "email_messages",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("recipient", sa.Text(), nullable=False),
        sa.Column("subject", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), server_default=sa.text("'queued'"), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('queued', 'sent', 'failed')", name=op.f("email_messages_status_check")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("email_messages_pkey")),
    )
    op.add_column("invitations", sa.Column("email_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("invitations_email_id_fkey"),
        "invitations",
        "email_messages",
        ["email_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(op.f("invitations_email_id_idx"), "invitations", ["email_id"])

    run_script(PROCRASTINATE_SQL.read_text(encoding="utf-8"))

    # Only the worker touches the queue; everyone else adds to it through queue_email().
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {', '.join(QUEUE_TABLES)} TO app_worker")
    op.execute(
        "GRANT USAGE ON SEQUENCE procrastinate_jobs_id_seq, procrastinate_events_id_seq, "
        "procrastinate_periodic_defers_id_seq TO app_worker"
    )
    op.execute("GRANT SELECT (id, status) ON email_messages TO app_rw")
    # What queue_email and the other functions need, as app_definer.
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON email_messages TO app_definer")
    op.execute("GRANT SELECT (id), INSERT ON procrastinate_jobs TO app_definer")
    op.execute("GRANT INSERT ON procrastinate_events TO app_definer")
    op.execute(
        "GRANT USAGE ON SEQUENCE procrastinate_jobs_id_seq, procrastinate_events_id_seq "
        "TO app_definer"
    )
    op.execute("RESET ROLE")

    op.execute("GRANT USAGE ON SCHEMA public TO dashboard_auth")
    op.execute("GRANT CREATE ON SCHEMA public TO app_definer")  # required to take ownership
    for signature, (callers, definition) in FUNCTIONS.items():
        op.execute(
            f"CREATE FUNCTION {definition} "
            "SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp"
        )
        op.execute(f"ALTER FUNCTION {signature} OWNER TO app_definer")
        op.execute(f"REVOKE EXECUTE ON FUNCTION {signature} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {signature} TO {callers}")
    op.execute("REVOKE CREATE ON SCHEMA public FROM app_definer")


def downgrade() -> None:
    for signature in FUNCTIONS:
        op.execute(f"DROP FUNCTION {signature}")
    op.execute("REVOKE USAGE ON SCHEMA public FROM dashboard_auth, app_worker")
    op.drop_index(op.f("invitations_email_id_idx"), "invitations")
    op.drop_constraint(op.f("invitations_email_id_fkey"), "invitations", type_="foreignkey")
    op.drop_column("invitations", "email_id")
    op.drop_table("email_messages")

    op.execute(f"DROP TABLE {', '.join(QUEUE_TABLES)} CASCADE")
    op.execute(
        """
        DO $$
        DECLARE
            name text;
        BEGIN
            FOR name IN SELECT oid::regprocedure::text FROM pg_proc
                         WHERE proname LIKE 'procrastinate\\_%'
            LOOP
                EXECUTE 'DROP FUNCTION IF EXISTS ' || name || ' CASCADE';
            END LOOP;
            FOR name IN SELECT typname FROM pg_type
                         WHERE typname LIKE 'procrastinate\\_%' AND typtype IN ('e', 'c')
            LOOP
                EXECUTE 'DROP TYPE IF EXISTS ' || quote_ident(name) || ' CASCADE';
            END LOOP;
        END
        $$
        """
    )
