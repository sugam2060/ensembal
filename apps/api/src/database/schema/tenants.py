from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, Integer, Text
from sqlmodel import Field, SQLModel

from database.schema.base import db_default, now_on_insert, tenant_fk, text_field, uuid_pk


class Tenant(SQLModel, table=True):
    __tablename__ = "tenants"
    __table_args__ = (
        CheckConstraint("length(name) BETWEEN 1 AND 200", name="name"),
        CheckConstraint("conversation_retention_days BETWEEN 1 AND 365", name="retention"),
    )

    id: UUID = uuid_pk()
    name: str = text_field()
    conversation_retention_days: int | None = db_default("30", Integer)
    created_at: datetime | None = now_on_insert()


class Membership(SQLModel, table=True):
    __tablename__ = "memberships"
    __table_args__ = (CheckConstraint("role IN ('owner', 'admin')", name="role"),)

    tenant_id: UUID = tenant_fk(primary_key=True)
    # Better Auth user id (the JWT "sub").
    user_id: str = Field(primary_key=True, sa_type=Text, index=True)
    role: str = text_field()
    created_at: datetime | None = now_on_insert()
