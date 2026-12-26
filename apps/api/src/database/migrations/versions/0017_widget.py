"""What the widget keeps about a conversation, and a daily limit that is on by default.

Revision ID: 0017
Revises: 0016
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | None = None
depends_on: str | None = None

DAILY_LIMIT = 2_000_000_000  # 200 credits, $2
CONSTRAINT = "credit_reservations_purpose_check"
PURPOSES = (
    "'rewrite', 'answer', 'judge', 'case_generation', 'embedding', 'caption', 'rerank', 'parse'"
)


def allow(purposes: str) -> None:
    op.drop_constraint(op.f(CONSTRAINT), "credit_reservations")
    op.create_check_constraint(op.f(CONSTRAINT), "credit_reservations", f"purpose IN ({purposes})")


def upgrade() -> None:
    allow(f"{PURPOSES}, 'summary'")
    op.add_column("conversations", sa.Column("resume_hash", sa.LargeBinary(), unique=True))
    op.add_column("conversations", sa.Column("origin", sa.Text()))
    op.add_column(
        "conversations", sa.Column("summary", sa.Text(), nullable=False, server_default="")
    )
    op.add_column(
        "conversations",
        sa.Column("summarized", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("conversations", sa.Column("answering_since", sa.DateTime(timezone=True)))
    # The widget's own id for a message, so that sending it again is not answering it again.
    op.add_column("messages", sa.Column("client_id", postgresql.UUID()))
    op.create_index(
        "messages_client_key",
        "messages",
        ["tenant_id", "conversation_id", "client_id"],
        unique=True,
        postgresql_where=sa.text("role = 'user'"),
    )
    op.alter_column(
        "assistant_credits", "widget_daily_limit_nanos", server_default=str(DAILY_LIMIT)
    )
    op.execute(
        f"UPDATE assistant_credits SET widget_daily_limit_nanos = {DAILY_LIMIT} "
        "WHERE widget_daily_limit_nanos IS NULL"
    )


def downgrade() -> None:
    op.execute("DELETE FROM credit_reservations WHERE purpose = 'summary'")
    allow(PURPOSES)
    op.alter_column("assistant_credits", "widget_daily_limit_nanos", server_default=None)
    op.drop_index("messages_client_key", "messages")
    op.drop_column("messages", "client_id")
    for column in ("answering_since", "summarized", "summary", "origin", "resume_hash"):
        op.drop_column("conversations", column)
