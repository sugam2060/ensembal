"""Credits and rate limits. Money is integer nano-USD."""

from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    ForeignKeyConstraint,
    Index,
    Integer,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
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


class CreditAccount(SQLModel, table=True):
    """The organization's money. `allocated_nanos` is the part given to assistants."""

    __tablename__ = "credit_accounts"
    __table_args__ = (
        # What is left unallocated can never be negative.
        CheckConstraint("allocated_nanos <= balance_nanos", name="allocated"),
    )

    tenant_id: UUID = tenant_fk(primary_key=True)
    # No CHECK on the sign: if a real cost ever exceeds its hold, record the truth.
    balance_nanos: int | None = db_default("0", BigInteger)
    allocated_nanos: int | None = db_default("0", BigInteger)


class AssistantCredit(SQLModel, table=True):
    """What one assistant may still spend. It spends nothing else."""

    __tablename__ = "assistant_credits"
    __table_args__ = (
        parent_fk("assistant_id", "assistants"),
        CheckConstraint("held_nanos >= 0", name="held"),
        CheckConstraint("widget_daily_limit_nanos >= 0", name="daily_limit"),
        CheckConstraint("widget_day_nanos >= 0", name="day_nanos"),
    )

    tenant_id: UUID = Field(primary_key=True)
    assistant_id: UUID = Field(primary_key=True)
    balance_nanos: int | None = db_default("0", BigInteger)
    held_nanos: int | None = db_default("0", BigInteger)
    # Null is no limit. A new assistant starts with one, so a public widget cannot empty it.
    widget_daily_limit_nanos: int | None = Field(
        default=None, sa_type=BigInteger, sa_column_kwargs={"server_default": "2000000000"}
    )
    widget_day: date | None = db_default("(now() AT TIME ZONE 'utc')::date", Date)
    widget_day_nanos: int | None = db_default("0", BigInteger)


class CreditTransfer(SQLModel, table=True):
    """Every move between the organization and an assistant. Negative takes credit back."""

    __tablename__ = "credit_transfers"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "assistant_id"],
            ["assistants.tenant_id", "assistants.id"],
            name="credit_transfers_assistant_fkey",
            ondelete="SET NULL (assistant_id)",
        ),
        CheckConstraint("amount_nanos <> 0", name="amount"),
        Index("credit_transfers_recent_idx", "tenant_id", text("created_at DESC")),
    )

    id: UUID = uuid_pk()
    tenant_id: UUID = tenant_fk()
    assistant_id: UUID | None = None
    amount_nanos: int = Field(sa_type=BigInteger)
    actor_id: str = text_field()
    created_at: datetime | None = now_on_insert()


class CreditPurchase(SQLModel, table=True):
    __tablename__ = "credit_purchases"
    __table_args__ = (
        CheckConstraint("amount_nanos > 0", name="amount"),
        Index("credit_purchases_recent_idx", "tenant_id", text("created_at DESC")),
    )

    id: UUID = uuid_pk()
    tenant_id: UUID = tenant_fk()
    amount_nanos: int = Field(sa_type=BigInteger)
    note: str = text_field()
    granted_by: str | None = db_default("session_user", Text)
    created_at: datetime | None = now_on_insert()


class CreditReservation(SQLModel, table=True):
    __tablename__ = "credit_reservations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "assistant_id"],
            ["assistants.tenant_id", "assistants.id"],
            name="credit_reservations_assistant_fkey",
            ondelete="SET NULL (assistant_id)",
        ),
        Index("credit_reservations_assistant_idx", "tenant_id", "assistant_id"),
        CheckConstraint(
            "purpose IN ('rewrite', 'answer', 'judge', 'case_generation', 'embedding', "
            "'caption', 'rerank', 'parse', 'summary', 'advice')",
            name="purpose",
        ),
        CheckConstraint("status IN ('held', 'settled', 'expired')", name="status"),
        CheckConstraint("held_nanos > 0", name="held"),
        CheckConstraint("actual_nanos >= 0", name="actual"),
        CheckConstraint(
            "(status = 'held') = (actual_nanos IS NULL AND settled_at IS NULL)", name="settled"
        ),
        Index("credit_reservations_recent_idx", "tenant_id", text("created_at DESC")),
        Index(
            "credit_reservations_open_idx",
            "created_at",
            postgresql_where=text("status = 'held'"),
        ),
    )

    id: UUID = uuid_pk()
    tenant_id: UUID = tenant_fk()
    assistant_id: UUID | None = None
    purpose: str = text_field()
    from_widget: bool
    model: str = text_field()
    status: str | None = db_default("'held'", Text)
    held_nanos: int = Field(sa_type=BigInteger)
    actual_nanos: int | None = Field(default=None, sa_type=BigInteger)
    input_tokens: int | None = None
    output_tokens: int | None = None
    cached_input_tokens: int | None = None
    cache_write_tokens: int | None = None
    # The rates and markup in force when the hold was made.
    price: dict[str, Any] | None = Field(default=None, sa_type=JSONB)
    created_at: datetime | None = now_on_insert()
    settled_at: datetime | None = timestamp()


class RateLimit(SQLModel, table=True):
    """No tenant_id: keyed by hashed IP or session id."""

    __tablename__ = "rate_limits"
    __table_args__ = {"prefixes": ["UNLOGGED"]}

    bucket: str = Field(primary_key=True, sa_type=Text)
    window_start: datetime = Field(primary_key=True, sa_type=TIMESTAMPTZ)
    hits: int | None = db_default("1", Integer)
