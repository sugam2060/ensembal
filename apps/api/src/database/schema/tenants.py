from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    Text,
    UniqueConstraint,
    text,
)
from sqlmodel import Field, SQLModel

from database.schema.base import (
    TIMESTAMPTZ,
    db_default,
    now_on_insert,
    parent_fk,
    tenant_fk,
    text_field,
    timestamp,
    uuid_pk,
)


class Tenant(SQLModel, table=True):
    __tablename__ = "tenants"
    __table_args__ = (
        CheckConstraint("length(name) BETWEEN 1 AND 200", name="name"),
        CheckConstraint("conversation_retention_days BETWEEN 1 AND 365", name="retention"),
    )

    id: UUID = uuid_pk()
    name: str = text_field()
    website_url: str | None = text_field(default=None)
    conversation_retention_days: int | None = db_default("30", Integer)
    created_at: datetime | None = now_on_insert()


class Membership(SQLModel, table=True):
    """A user's place in an account. The owner is the user who created it."""

    __tablename__ = "memberships"
    __table_args__ = (
        CheckConstraint("role IN ('owner', 'admin', 'member')", name="role"),
        Index(
            "memberships_one_owner",
            "tenant_id",
            unique=True,
            postgresql_where=text("role = 'owner'"),
        ),
    )

    tenant_id: UUID = tenant_fk(primary_key=True)
    # Better Auth user id (the JWT "sub").
    user_id: str = Field(primary_key=True, sa_type=Text, index=True)
    role: str = text_field()
    # Copied from the JWT: the auth tables belong to the dashboard's schema.
    email: str = text_field()
    name: str = text_field()
    created_at: datetime | None = now_on_insert()


class AssistantMember(SQLModel, table=True):
    """What a "member" may do in one workspace. Owners and admins need no row."""

    __tablename__ = "assistant_members"
    __table_args__ = (
        parent_fk("assistant_id", "assistants"),
        ForeignKeyConstraint(
            ["tenant_id", "user_id"],
            ["memberships.tenant_id", "memberships.user_id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("role IN ('editor', 'viewer')", name="role"),
        Index(None, "tenant_id", "user_id"),
    )

    tenant_id: UUID
    assistant_id: UUID = Field(primary_key=True)
    user_id: str = Field(primary_key=True, sa_type=Text)
    role: str = text_field()
    created_at: datetime | None = now_on_insert()


class Invitation(SQLModel, table=True):
    __tablename__ = "invitations"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        CheckConstraint("account_role IN ('admin', 'member')", name="account_role"),
        CheckConstraint("email = lower(email)", name="email"),
        Index(
            "invitations_one_pending",
            "tenant_id",
            "email",
            unique=True,
            postgresql_where=text("accepted_at IS NULL AND revoked_at IS NULL"),
        ),
    )

    id: UUID = uuid_pk()
    tenant_id: UUID = tenant_fk()
    email: str = text_field()
    account_role: str = text_field()
    token_hash: bytes = Field(sa_type=LargeBinary, unique=True)  # the token is never stored
    invited_by: str = text_field()
    created_at: datetime | None = now_on_insert()
    expires_at: datetime = Field(sa_type=TIMESTAMPTZ)
    accepted_at: datetime | None = timestamp()
    revoked_at: datetime | None = timestamp()
    email_id: UUID | None = Field(
        default=None, foreign_key="email_messages.id", ondelete="SET NULL", index=True
    )


class InvitationAssistant(SQLModel, table=True):
    __tablename__ = "invitation_assistants"
    __table_args__ = (
        parent_fk("invitation_id", "invitations"),
        parent_fk("assistant_id", "assistants"),
        CheckConstraint("role IN ('editor', 'viewer')", name="role"),
    )

    tenant_id: UUID
    invitation_id: UUID = Field(primary_key=True)
    assistant_id: UUID = Field(primary_key=True)
    role: str = text_field()
