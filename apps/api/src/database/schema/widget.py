"""Widget access and what visitors produce."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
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
    text_field,
    timestamp,
    uuid_pk,
)


class PublishableKey(SQLModel, table=True):
    __tablename__ = "publishable_keys"
    __table_args__ = (
        parent_fk("assistant_id", "assistants"),
        CheckConstraint("key ~ '^pk_(live|test)_[A-Za-z0-9]{24,}$'", name="key"),
        Index(None, "tenant_id", "assistant_id"),
    )

    id: UUID = uuid_pk()
    tenant_id: UUID
    assistant_id: UUID
    key: str = text_field(unique=True)  # public by design, so stored as is
    created_at: datetime | None = now_on_insert()
    revoked_at: datetime | None = timestamp()


class AllowedOrigin(SQLModel, table=True):
    __tablename__ = "allowed_origins"
    __table_args__ = (
        parent_fk("assistant_id", "assistants"),
        # scheme://host[:port], lower case, no path
        CheckConstraint("origin ~ '^https?://[a-z0-9.-]+(:[0-9]{1,5})?$'", name="origin"),
    )

    tenant_id: UUID = Field(primary_key=True)
    assistant_id: UUID = Field(primary_key=True)
    origin: str = Field(primary_key=True, sa_type=Text)
    created_at: datetime | None = now_on_insert()


class WidgetSession(SQLModel, table=True):
    __tablename__ = "widget_sessions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        parent_fk("assistant_id", "assistants"),
        Index(None, "tenant_id", "expires_at"),
    )

    id: UUID = uuid_pk()
    tenant_id: UUID
    assistant_id: UUID
    token_hash: bytes = Field(sa_type=LargeBinary, unique=True)  # the token is never stored
    origin: str = text_field()
    created_at: datetime | None = now_on_insert()
    expires_at: datetime = Field(sa_type=TIMESTAMPTZ)


class Conversation(SQLModel, table=True):
    __tablename__ = "conversations"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        parent_fk("assistant_id", "assistants"),
        parent_fk("widget_session_id", "widget_sessions", ondelete="SET NULL (widget_session_id)"),
        CheckConstraint("source IN ('widget', 'test')", name="source"),
        Index("conversations_recent_idx", "tenant_id", text("last_message_at DESC")),
        Index(None, "tenant_id", "widget_session_id"),
    )

    id: UUID = uuid_pk()
    tenant_id: UUID
    assistant_id: UUID
    widget_session_id: UUID | None = None
    source: str = text_field()
    origin: str | None = text_field(default=None)
    # The visitor holds the key itself: it is what lets them carry the chat on.
    resume_hash: bytes | None = Field(default=None, sa_type=LargeBinary, unique=True)
    summary: str | None = db_default("''", Text)  # of the turns no longer sent whole
    summarized: int | None = db_default("0", Integer)  # how many messages that covers
    answering_since: datetime | None = timestamp()  # one reply at a time
    created_at: datetime | None = now_on_insert()
    last_message_at: datetime | None = now_on_insert()


class Message(SQLModel, table=True):
    __tablename__ = "messages"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        parent_fk("conversation_id", "conversations"),
        parent_fk("assistant_version_id", "assistant_versions", ondelete=None),
        CheckConstraint("role IN ('user', 'assistant')", name="role"),
        CheckConstraint("status IN ('complete', 'cannot_answer', 'error')", name="status"),
        CheckConstraint("cost_nanos >= 0", name="cost"),
        Index(None, "tenant_id", "conversation_id", "created_at"),
        Index(
            "messages_client_key",
            "tenant_id",
            "conversation_id",
            "client_id",
            unique=True,
            postgresql_where=text("role = 'user'"),
        ),
    )

    id: UUID = uuid_pk()
    tenant_id: UUID
    conversation_id: UUID
    assistant_version_id: UUID
    client_id: UUID | None = None
    role: str = text_field()
    content: str = text_field()
    status: str | None = db_default("'complete'", Text)
    cannot_answer_reason: str | None = text_field(default=None)
    cost_nanos: int | None = Field(default=None, sa_type=BigInteger)
    first_token_ms: int | None = None
    latency_ms: int | None = None
    created_at: datetime | None = now_on_insert()


class MessageCitation(SQLModel, table=True):
    __tablename__ = "message_citations"
    __table_args__ = (
        parent_fk("message_id", "messages"),
        parent_fk("document_id", "documents"),
        parent_fk("chunk_id", "chunks", ondelete="SET NULL (chunk_id)"),
        CheckConstraint("number > 0", name="number"),
        Index(None, "tenant_id", "chunk_id"),
    )

    tenant_id: UUID
    message_id: UUID = Field(primary_key=True)
    number: int = Field(primary_key=True)
    document_id: UUID
    chunk_id: UUID | None = None  # cleared when the document's content is deleted


class Ticket(SQLModel, table=True):
    __tablename__ = "tickets"
    __table_args__ = (
        parent_fk("assistant_id", "assistants"),
        parent_fk("conversation_id", "conversations", ondelete="SET NULL (conversation_id)"),
        CheckConstraint("length(email) BETWEEN 3 AND 320", name="email"),
        CheckConstraint("length(question) BETWEEN 1 AND 5000", name="question"),
        CheckConstraint("status IN ('open', 'closed')", name="status"),
        Index("tickets_open_idx", "tenant_id", "status", text("created_at DESC")),
        Index(None, "tenant_id", "conversation_id"),
    )

    id: UUID = uuid_pk()
    tenant_id: UUID
    assistant_id: UUID
    conversation_id: UUID | None = None
    email: str = text_field()
    question: str = text_field()
    status: str | None = db_default("'open'", Text)
    created_at: datetime | None = now_on_insert()
