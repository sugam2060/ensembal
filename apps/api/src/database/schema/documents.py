from datetime import datetime
from typing import Any
from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    Computed,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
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


class Document(SQLModel, table=True):
    __tablename__ = "documents"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        UniqueConstraint("tenant_id", "assistant_id", "id"),
        parent_fk("assistant_id", "assistants"),
        CheckConstraint("length(title) BETWEEN 1 AND 300", name="title"),
        Index("documents_recent_idx", "tenant_id", text("created_at DESC")),
        Index(
            "documents_live_title_idx",
            "tenant_id",
            "assistant_id",
            "title",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    id: UUID = uuid_pk()
    tenant_id: UUID = tenant_fk()
    assistant_id: UUID  # documents belong to one workspace
    title: str = text_field()
    created_at: datetime | None = now_on_insert()
    deleted_at: datetime | None = timestamp()


class DocumentVersion(SQLModel, table=True):
    __tablename__ = "document_versions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        UniqueConstraint("tenant_id", "assistant_id", "id"),
        UniqueConstraint("tenant_id", "document_id", "number"),
        ForeignKeyConstraint(
            ["tenant_id", "assistant_id", "document_id"],
            ["documents.tenant_id", "documents.assistant_id", "documents.id"],
            name="document_versions_document_fkey",
            ondelete="CASCADE",
        ),
        CheckConstraint("number > 0", name="number"),
        CheckConstraint(
            "media_type IN ('application/pdf', 'text/markdown', 'text/plain')", name="media_type"
        ),
        CheckConstraint("size_bytes BETWEEN 1 AND 20971520", name="size"),  # 20 MB
        CheckConstraint("page_count BETWEEN 1 AND 500", name="page_count"),
        CheckConstraint("status IN ('pending', 'processing', 'ready', 'failed')", name="status"),
        CheckConstraint(
            "content_deleted_at IS NOT NULL OR storage_key IS NOT NULL", name="storage_key"
        ),
    )

    id: UUID = uuid_pk()
    tenant_id: UUID
    assistant_id: UUID
    document_id: UUID
    number: int = Field(sa_type=Integer)
    storage_key: str | None = text_field(default=None)
    media_type: str = text_field()
    size_bytes: int = Field(sa_type=BigInteger)
    page_count: int | None = None
    content_sha256: bytes = Field(sa_type=LargeBinary)
    status: str | None = db_default("'pending'", Text)
    error_code: str | None = text_field(default=None)
    # The provider's job and the hold paying for it, so a retry collects instead of resending.
    parse_job_id: str | None = text_field(default=None)
    parse_reservation_id: UUID | None = None
    created_at: datetime | None = now_on_insert()
    # Tombstone: the file and chunks are gone, the row stays so version history holds.
    content_deleted_at: datetime | None = timestamp()


class Chunk(SQLModel, table=True):
    __tablename__ = "chunks"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        UniqueConstraint("document_version_id", "embedding_model", "ordinal"),
        parent_fk("document_version_id", "document_versions"),
        CheckConstraint("ordinal >= 0", name="ordinal"),
        CheckConstraint("token_count > 0", name="token_count"),
        CheckConstraint("kind IN ('text', 'table', 'figure')", name="kind"),
        # To copy the vector of text that was embedded before.
        Index(None, "tenant_id", "content_hash"),
        # Exact vector search: filter by these, then sort by distance. No HNSW yet.
        Index(None, "tenant_id", "document_version_id", "embedding_model"),
        Index("chunks_search_idx", "search", postgresql_using="gin"),
    )

    id: UUID = uuid_pk()
    tenant_id: UUID
    document_version_id: UUID
    ordinal: int
    heading: str | None = text_field(default=None)
    page: int | None = None
    content: str = text_field()
    token_count: int
    embedding: Any = Field(sa_type=Vector)  # no fixed size, so Phase 1 can compare models
    embedding_model: str = text_field()
    kind: str = text_field()
    content_hash: bytes = Field(sa_type=LargeBinary)
    image_key: str | None = text_field(default=None)
    search: str | None = Field(
        default=None,
        sa_column=Column(TSVECTOR, Computed("to_tsvector('english', content)", persisted=True)),
    )
