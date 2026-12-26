from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    ForeignKeyConstraint,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from database.schema.base import (
    db_default,
    now_on_insert,
    parent_fk,
    tenant_fk,
    text_field,
    timestamp,
    uuid_pk,
)


class Assistant(SQLModel, table=True):
    __tablename__ = "assistants"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        # The published pointer can only name a version of this same assistant.
        ForeignKeyConstraint(
            ["tenant_id", "id", "published_version_id"],
            [
                "assistant_versions.tenant_id",
                "assistant_versions.assistant_id",
                "assistant_versions.id",
            ],
            name="assistants_published_version_fkey",
            use_alter=True,  # the two tables reference each other
        ),
        CheckConstraint("length(name) BETWEEN 1 AND 200", name="name"),
        CheckConstraint("length(greeting) <= 500", name="greeting"),
        CheckConstraint("position IN ('left', 'right')", name="position"),
    )

    id: UUID = uuid_pk()
    tenant_id: UUID = tenant_fk()
    name: str = text_field()
    published_version_id: UUID | None = None
    # Presentation settings are not versioned, so changing them needs no eval run.
    greeting: str | None = db_default("''", Text)
    theme: dict[str, Any] | None = db_default("'{}'", JSONB)
    position: str | None = db_default("'right'", Text)
    created_at: datetime | None = now_on_insert()


class AssistantVersion(SQLModel, table=True):
    __tablename__ = "assistant_versions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        UniqueConstraint("tenant_id", "assistant_id", "id"),
        UniqueConstraint("tenant_id", "assistant_id", "number"),
        parent_fk("assistant_id", "assistants"),
        CheckConstraint("number > 0", name="number"),
        CheckConstraint("status IN ('draft', 'frozen')", name="status"),
        CheckConstraint("length(instructions) <= 20000", name="instructions"),
        CheckConstraint("(status = 'frozen') = (frozen_at IS NOT NULL)", name="frozen_at"),
        Index(
            "one_draft_per_assistant",
            "assistant_id",
            unique=True,
            postgresql_where=text("status = 'draft'"),
        ),
    )

    id: UUID = uuid_pk()
    tenant_id: UUID
    assistant_id: UUID
    number: int = Field(sa_type=Integer)
    status: str | None = db_default("'draft'", Text)
    instructions: str = text_field()
    model: str = text_field(foreign_key="ai_models.model_id")
    retrieval_settings: dict[str, Any] = Field(sa_type=JSONB)
    created_at: datetime | None = now_on_insert()
    frozen_at: datetime | None = timestamp()


class AssistantVersionDocument(SQLModel, table=True):
    __tablename__ = "assistant_version_documents"
    __table_args__ = (
        # Both sides carry assistant_id: a version cannot use another workspace's document.
        ForeignKeyConstraint(
            ["tenant_id", "assistant_id", "assistant_version_id"],
            [
                "assistant_versions.tenant_id",
                "assistant_versions.assistant_id",
                "assistant_versions.id",
            ],
            name="avd_version_fkey",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "assistant_id", "document_version_id"],
            [
                "document_versions.tenant_id",
                "document_versions.assistant_id",
                "document_versions.id",
            ],
            name="avd_document_fkey",
        ),
        Index(None, "tenant_id", "document_version_id"),
    )

    tenant_id: UUID
    assistant_id: UUID
    assistant_version_id: UUID = Field(primary_key=True)
    document_version_id: UUID = Field(primary_key=True)
