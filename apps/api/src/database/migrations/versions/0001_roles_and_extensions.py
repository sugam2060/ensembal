"""Roles, the vector extension and the Better Auth schema.

Revision ID: 0001
"""

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | None = None
depends_on: str | None = None

# Login users are created per environment and granted exactly one of these.
ROLES = (
    "app_owner",  # owns the tables
    "app_rw",  # API and worker
    "app_operator",  # operator CLI only, never the API
    "app_definer",  # owns the cross-tenant functions, nothing else
    "dashboard_auth",  # Better Auth, its own schema only
)


def upgrade() -> None:
    # Roles belong to the whole server, so another database may have created them.
    for role in ROLES:
        op.execute(
            f"""
            DO $$ BEGIN
                IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{role}') THEN
                    CREATE ROLE {role} NOLOGIN;
                END IF;
            END $$
            """
        )
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE SCHEMA auth AUTHORIZATION dashboard_auth")
    op.execute("GRANT USAGE, CREATE ON SCHEMA public TO app_owner")
    op.execute("GRANT USAGE ON SCHEMA public TO app_rw, app_operator, app_definer")


def downgrade() -> None:
    op.execute("REVOKE USAGE ON SCHEMA public FROM app_rw, app_operator, app_definer")
    op.execute("REVOKE USAGE, CREATE ON SCHEMA public FROM app_owner")
    op.execute("DROP SCHEMA auth CASCADE")
    op.execute("DROP EXTENSION vector")
