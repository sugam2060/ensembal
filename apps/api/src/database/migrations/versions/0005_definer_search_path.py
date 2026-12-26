"""Put pg_temp last in the search_path of every SECURITY DEFINER function.

Unlisted, it is searched first, so a temporary table could shadow a real one
inside a function that reads across tenants.

Revision ID: 0005
Revises: 0004
"""

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | None = None
depends_on: str | None = None

FUNCTIONS = (
    "resolve_publishable_key(text)",
    "memberships_for_user(text)",
    "stale_reservations(integer)",
    "tenants_with_expired_conversations(integer)",
    "operator_usage(timestamptz, timestamptz)",
    "find_invitation(bytea)",
)


def upgrade() -> None:
    for function in FUNCTIONS:
        op.execute(f"ALTER FUNCTION {function} SET search_path = pg_catalog, public, pg_temp")


def downgrade() -> None:
    for function in FUNCTIONS:
        op.execute(f"ALTER FUNCTION {function} SET search_path = pg_catalog, public")
