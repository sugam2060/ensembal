"""Queue a template name and its values; the worker renders the email.

Revision ID: 0008
Revises: 0007
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | None = None
depends_on: str | None = None

# name: (who may call it, definition)
Functions = dict[str, tuple[str, str]]


def queue_email(params: str, columns: str, values: str) -> str:
    return f"""queue_email({params}) RETURNS uuid AS $$
        DECLARE
            new_id uuid;
        BEGIN
            INSERT INTO email_messages (recipient, {columns})
                VALUES (p_recipient, {values})
                RETURNING id INTO new_id;
            -- Same transaction: the job exists exactly when the message does.
            -- It carries only the id, because job arguments are logged.
            PERFORM procrastinate_defer_jobs_v2(ARRAY[ROW(
                'mail', 'mail:send_email', 0, NULL, NULL,
                jsonb_build_object('email_id', new_id), NULL, 'ordered'
            )::procrastinate_job_to_defer_v2]);
            RETURN new_id;
        END
        $$ LANGUAGE plpgsql"""


def record_attempt(secret: str) -> str:
    return f"""record_email_attempt(p_id uuid, p_status text, p_error text) RETURNS void AS $$
            UPDATE email_messages
               SET status = p_status,
                   error = p_error,
                   attempts = attempts + 1,
                   -- It holds a secret link: keep it only while it is needed.
                   {secret} = CASE WHEN p_status = 'queued' THEN {secret} END,
                   updated_at = now()
             WHERE id = p_id AND status = 'queued'
        $$ LANGUAGE sql"""


def email_to_send(columns: str, selected: str) -> str:
    return f"""email_to_send(p_id uuid)
        RETURNS TABLE ({columns}) AS $$
            SELECT {selected} FROM email_messages m
             WHERE m.id = p_id AND m.status = 'queued'
        $$ LANGUAGE sql STABLE"""


TEMPLATED: Functions = {
    "queue_email(text, text, jsonb)": (
        "app_rw, dashboard_auth",
        queue_email(
            "p_recipient text, p_template text, p_data jsonb",
            "template, data",
            "p_template, p_data",
        ),
    ),
    "email_to_send(uuid)": (
        "app_worker",
        email_to_send(
            "recipient text, template text, data jsonb", "m.recipient, m.template, m.data"
        ),
    ),
    "record_email_attempt(uuid, text, text)": ("app_worker", record_attempt("data")),
}

PLAIN: Functions = {
    "queue_email(text, text, text)": (
        "app_rw, dashboard_auth",
        queue_email(
            "p_recipient text, p_subject text, p_body text", "subject, body", "p_subject, p_body"
        ),
    ),
    "email_to_send(uuid)": (
        "app_worker",
        email_to_send("recipient text, subject text, body text", "m.recipient, m.subject, m.body"),
    ),
    "record_email_attempt(uuid, text, text)": ("app_worker", record_attempt("body")),
}

# An email queued in one shape cannot be sent in the other. It can be requested again.
GIVE_UP_WAITING = (
    "UPDATE email_messages SET status = 'failed', error = 'Migrated' WHERE status = 'queued'"
)


def create(functions: Functions) -> None:
    op.execute("GRANT CREATE ON SCHEMA public TO app_definer")  # required to take ownership
    for signature, (callers, definition) in functions.items():
        op.execute(
            f"CREATE FUNCTION {definition} "
            "SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp"
        )
        op.execute(f"ALTER FUNCTION {signature} OWNER TO app_definer")
        op.execute(f"REVOKE EXECUTE ON FUNCTION {signature} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {signature} TO {callers}")
    op.execute("REVOKE CREATE ON SCHEMA public FROM app_definer")


def drop(functions: Functions) -> None:
    for signature in functions:
        op.execute(f"DROP FUNCTION {signature}")


def upgrade() -> None:
    drop(PLAIN)
    op.execute(GIVE_UP_WAITING)
    op.alter_column("email_messages", "subject", new_column_name="template")
    op.drop_column("email_messages", "body")
    op.add_column("email_messages", sa.Column("data", postgresql.JSONB(), nullable=True))
    create(TEMPLATED)


def downgrade() -> None:
    drop(TEMPLATED)
    op.execute(GIVE_UP_WAITING)
    op.drop_column("email_messages", "data")
    op.add_column("email_messages", sa.Column("body", sa.Text(), nullable=True))
    op.alter_column("email_messages", "template", new_column_name="subject")
    create(PLAIN)
