"""Account roles, workspace members, invitations, and workspace-owned documents.

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | None = None
depends_on: str | None = None

TENANT_TABLES = ("assistant_members", "invitations", "invitation_assistants")

AVD = "assistant_version_documents"
# The keys as they were in 0002, restored on downgrade.
OLD_AVD_VERSION = "assistant_version_documents_tenant_id_assistant_version_id_fkey"
OLD_AVD_DOCUMENT = "assistant_version_documents_tenant_id_document_version_id_fkey"
OLD_DOCUMENT = "document_versions_tenant_id_document_id_fkey"
WORKSPACE_KEY = ["tenant_id", "assistant_id", "id"]

OWNER_GUARD = """
    CREATE FUNCTION protect_owner() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        IF TG_OP = 'UPDATE' THEN
            IF (OLD.role = 'owner' OR NEW.role = 'owner')
               AND (OLD.role, OLD.tenant_id, OLD.user_id)
                   IS DISTINCT FROM (NEW.role, NEW.tenant_id, NEW.user_id) THEN
                RAISE EXCEPTION 'the owner cannot be changed';
            END IF;
            RETURN NEW;
        END IF;
        -- Deleting the whole account removes the tenant first, then cascades here.
        IF OLD.role = 'owner' AND EXISTS (SELECT 1 FROM tenants WHERE id = OLD.tenant_id) THEN
            RAISE EXCEPTION 'the owner cannot be removed';
        END IF;
        RETURN OLD;
    END $$
"""

FIND_INVITATION = """
    CREATE FUNCTION find_invitation(p_token_hash bytea)
    RETURNS TABLE (tenant_id uuid, invitation_id uuid) AS $$
        SELECT i.tenant_id, i.id FROM invitations i WHERE i.token_hash = p_token_hash
    $$ LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, public
"""


def timestamps(*names: str) -> list[sa.Column[object]]:
    return [sa.Column(name, sa.DateTime(timezone=True), nullable=True) for name in names]


def created_at() -> sa.Column[object]:
    return sa.Column(
        "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def upgrade() -> None:
    op.execute("SET ROLE app_owner")
    upgrade_tables()
    upgrade_security()
    op.execute("RESET ROLE")

    op.execute("GRANT CREATE ON SCHEMA public TO app_definer")  # required to take ownership
    op.execute(FIND_INVITATION)
    op.execute("ALTER FUNCTION find_invitation(bytea) OWNER TO app_definer")
    op.execute("REVOKE EXECUTE ON FUNCTION find_invitation(bytea) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION find_invitation(bytea) TO app_rw")
    op.execute("REVOKE CREATE ON SCHEMA public FROM app_definer")


def upgrade_tables() -> None:
    op.add_column("tenants", sa.Column("website_url", sa.Text(), nullable=True))

    op.add_column("memberships", sa.Column("email", sa.Text(), nullable=False))
    op.add_column("memberships", sa.Column("name", sa.Text(), nullable=False))
    op.drop_constraint(op.f("memberships_role_check"), "memberships")
    op.create_check_constraint(
        op.f("memberships_role_check"), "memberships", "role IN ('owner', 'admin', 'member')"
    )
    op.create_index(
        "memberships_one_owner",
        "memberships",
        ["tenant_id"],
        unique=True,
        postgresql_where=sa.text("role = 'owner'"),
    )

    op.create_table(
        "assistant_members",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("assistant_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Text(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        created_at(),
        sa.CheckConstraint(
            "role IN ('editor', 'viewer')", name=op.f("assistant_members_role_check")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "assistant_id"],
            ["assistants.tenant_id", "assistants.id"],
            name=op.f("assistant_members_tenant_id_assistant_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "user_id"],
            ["memberships.tenant_id", "memberships.user_id"],
            name=op.f("assistant_members_tenant_id_user_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("assistant_id", "user_id", name=op.f("assistant_members_pkey")),
    )
    op.create_index(
        op.f("assistant_members_tenant_id_user_id_idx"),
        "assistant_members",
        ["tenant_id", "user_id"],
    )

    op.create_table(
        "invitations",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("account_role", sa.Text(), nullable=False),
        sa.Column("token_hash", sa.LargeBinary(), nullable=False),
        sa.Column("invited_by", sa.Text(), nullable=False),
        created_at(),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        *timestamps("accepted_at", "revoked_at"),
        sa.CheckConstraint(
            "account_role IN ('admin', 'member')", name=op.f("invitations_account_role_check")
        ),
        sa.CheckConstraint("email = lower(email)", name=op.f("invitations_email_check")),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("invitations_tenant_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("invitations_pkey")),
        sa.UniqueConstraint("tenant_id", "id", name=op.f("invitations_tenant_id_id_key")),
        sa.UniqueConstraint("token_hash", name=op.f("invitations_token_hash_key")),
    )
    op.create_index(
        "invitations_one_pending",
        "invitations",
        ["tenant_id", "email"],
        unique=True,
        postgresql_where=sa.text("accepted_at IS NULL AND revoked_at IS NULL"),
    )

    op.create_table(
        "invitation_assistants",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("invitation_id", sa.Uuid(), nullable=False),
        sa.Column("assistant_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "role IN ('editor', 'viewer')", name=op.f("invitation_assistants_role_check")
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "assistant_id"],
            ["assistants.tenant_id", "assistants.id"],
            name=op.f("invitation_assistants_tenant_id_assistant_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "invitation_id"],
            ["invitations.tenant_id", "invitations.id"],
            name=op.f("invitation_assistants_tenant_id_invitation_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "invitation_id", "assistant_id", name=op.f("invitation_assistants_pkey")
        ),
    )

    # Documents become workspace-owned. Parents get their unique key before
    # children point at it.
    op.add_column("documents", sa.Column("assistant_id", sa.Uuid(), nullable=False))
    op.create_unique_constraint(
        op.f("documents_tenant_id_assistant_id_id_key"), "documents", WORKSPACE_KEY
    )
    op.create_foreign_key(
        op.f("documents_tenant_id_assistant_id_fkey"),
        "documents",
        "assistants",
        ["tenant_id", "assistant_id"],
        ["tenant_id", "id"],
        ondelete="CASCADE",
    )

    op.add_column("document_versions", sa.Column("assistant_id", sa.Uuid(), nullable=False))
    op.create_unique_constraint(
        op.f("document_versions_tenant_id_assistant_id_id_key"), "document_versions", WORKSPACE_KEY
    )
    op.drop_constraint(op.f(OLD_DOCUMENT), "document_versions", type_="foreignkey")
    op.create_foreign_key(
        "document_versions_document_fkey",
        "document_versions",
        "documents",
        ["tenant_id", "assistant_id", "document_id"],
        WORKSPACE_KEY,
        ondelete="CASCADE",
    )

    op.add_column(AVD, sa.Column("assistant_id", sa.Uuid(), nullable=False))
    op.drop_constraint(op.f(OLD_AVD_VERSION), AVD, type_="foreignkey")
    op.drop_constraint(op.f(OLD_AVD_DOCUMENT), AVD, type_="foreignkey")
    op.create_foreign_key(
        "avd_version_fkey",
        AVD,
        "assistant_versions",
        ["tenant_id", "assistant_id", "assistant_version_id"],
        WORKSPACE_KEY,
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "avd_document_fkey",
        AVD,
        "document_versions",
        ["tenant_id", "assistant_id", "document_version_id"],
        WORKSPACE_KEY,
    )


def upgrade_security() -> None:
    for table in TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} "
            "USING (tenant_id = current_tenant_id()) WITH CHECK (tenant_id = current_tenant_id())"
        )
    op.execute(OWNER_GUARD)
    op.execute(
        "CREATE TRIGGER memberships_protect_owner BEFORE UPDATE OR DELETE ON memberships "
        "FOR EACH ROW EXECUTE FUNCTION protect_owner()"
    )
    op.execute(f"GRANT SELECT, INSERT ON {', '.join(TENANT_TABLES)} TO app_rw")
    op.execute("GRANT UPDATE (role) ON assistant_members TO app_rw")
    op.execute("GRANT DELETE ON assistant_members TO app_rw")
    op.execute("GRANT UPDATE (accepted_at, revoked_at) ON invitations TO app_rw")
    op.execute("GRANT UPDATE (website_url) ON tenants TO app_rw")
    op.execute("GRANT SELECT (id, tenant_id, token_hash) ON invitations TO app_definer")
    op.execute("CREATE POLICY definer_read ON invitations FOR SELECT TO app_definer USING (true)")


def downgrade() -> None:
    op.execute("DROP FUNCTION find_invitation(bytea)")
    op.execute("SET ROLE app_owner")
    op.execute("REVOKE UPDATE (website_url) ON tenants FROM app_rw")
    op.execute("DROP TRIGGER memberships_protect_owner ON memberships")
    op.execute("DROP FUNCTION protect_owner()")

    op.drop_constraint("avd_document_fkey", AVD, type_="foreignkey")
    op.drop_constraint("avd_version_fkey", AVD, type_="foreignkey")
    op.create_foreign_key(
        op.f(OLD_AVD_VERSION),
        AVD,
        "assistant_versions",
        ["tenant_id", "assistant_version_id"],
        ["tenant_id", "id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        op.f(OLD_AVD_DOCUMENT),
        AVD,
        "document_versions",
        ["tenant_id", "document_version_id"],
        ["tenant_id", "id"],
    )
    op.drop_column(AVD, "assistant_id")

    op.drop_constraint("document_versions_document_fkey", "document_versions", type_="foreignkey")
    op.create_foreign_key(
        op.f(OLD_DOCUMENT),
        "document_versions",
        "documents",
        ["tenant_id", "document_id"],
        ["tenant_id", "id"],
        ondelete="CASCADE",
    )
    op.drop_column("document_versions", "assistant_id")  # drops its unique key too
    op.drop_column("documents", "assistant_id")

    for table in ("invitation_assistants", "invitations", "assistant_members"):
        op.drop_table(table)

    # Fails if any "member" rows exist: that is a role the old schema cannot hold.
    op.drop_index("memberships_one_owner", "memberships")
    op.drop_constraint(op.f("memberships_role_check"), "memberships")
    op.create_check_constraint(
        op.f("memberships_role_check"), "memberships", "role IN ('owner', 'admin')"
    )
    op.drop_column("memberships", "name")
    op.drop_column("memberships", "email")
    op.drop_column("tenants", "website_url")
    op.execute("RESET ROLE")
