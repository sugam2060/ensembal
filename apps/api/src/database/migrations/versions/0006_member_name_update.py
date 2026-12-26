"""Let the app keep a member's name in step with their login.

Revision ID: 0006
Revises: 0005
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("GRANT UPDATE (name) ON memberships TO app_rw")


def downgrade() -> None:
    op.execute("REVOKE UPDATE (name) ON memberships FROM app_rw")
