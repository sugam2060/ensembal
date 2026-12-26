"""Emails waiting to be sent. Written only through the functions in migration 0007."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import CheckConstraint, Integer, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from database.schema.base import db_default, now_on_insert, text_field, timestamp, uuid_pk


class EmailMessage(SQLModel, table=True):
    """No tenant_id: sign-up and password emails belong to no account."""

    __tablename__ = "email_messages"
    __table_args__ = (CheckConstraint("status IN ('queued', 'sent', 'failed')", name="status"),)

    id: UUID = uuid_pk()
    recipient: str = text_field()
    template: str = text_field()
    # The values for the template, among them a secret link: cleared once the outcome is known.
    data: dict[str, Any] | None = Field(default=None, sa_type=JSONB)
    status: str | None = db_default("'queued'", Text)
    attempts: int | None = db_default("0", Integer)
    error: str | None = text_field(default=None)  # an exception type, never its message
    created_at: datetime | None = now_on_insert()
    updated_at: datetime | None = timestamp()
