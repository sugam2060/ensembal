"""Credits and rate limits. Money is integer nano-USD."""

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, Date, Index, Integer, Text, text
from sqlmodel import Field, SQLModel

from database.schema.base import (
    TIMESTAMPTZ,
    db_default,
    now_on_insert,
    tenant_fk,
    text_field,
    timestamp,
    uuid_pk,
)


class CreditAccount(SQLModel, table=True):
    __tablename__ = "credit_accounts"
    __table_args__ = (
        CheckConstraint("reserved_nanos >= 0", name="reserved"),
        CheckConstraint("widget_daily_limit_nanos >= 0", name="daily_limit"),
        CheckConstraint("widget_day_nanos >= 0", name="day_nanos"),
    )

    tenant_id: UUID = tenant_fk(primary_key=True)
    # No CHECK: if a real cost ever exceeds its hold, record the truth.
    balance_nanos: int | None = db_default("0", BigInteger)
    reserved_nanos: int | None = db_default("0", BigInteger)
    widget_daily_limit_nanos: int | None = Field(default=None, sa_type=BigInteger)
    widget_day: date | None = db_default("(now() AT TIME ZONE 'utc')::date", Date)
    widget_day_nanos: int | None = db_default("0", BigInteger)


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
        CheckConstraint(
            "purpose IN ('rewrite', 'answer', 'judge', 'case_generation', 'embedding')",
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
    purpose: str = text_field()
    from_widget: bool
    model: str = text_field()
    status: str | None = db_default("'held'", Text)
    held_nanos: int = Field(sa_type=BigInteger)
    actual_nanos: int | None = Field(default=None, sa_type=BigInteger)
    input_tokens: int | None = None
    output_tokens: int | None = None
    created_at: datetime | None = now_on_insert()
    settled_at: datetime | None = timestamp()


class RateLimit(SQLModel, table=True):
    """No tenant_id: keyed by hashed IP or session id."""

    __tablename__ = "rate_limits"
    __table_args__ = {"prefixes": ["UNLOGGED"]}

    bucket: str = Field(primary_key=True, sa_type=Text)
    window_start: datetime = Field(primary_key=True, sa_type=TIMESTAMPTZ)
    hits: int | None = db_default("1", Integer)
