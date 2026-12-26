"""Amounts are integer nano-USD. `credit_nanos` says how many make one credit."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, field_validator

from core.schemas import Input

LIMIT = 10**18  # fits a Postgres bigint


class Transfer(Input):
    """Positive gives the assistant credit, negative takes it back."""

    amount_nanos: int

    @field_validator("amount_nanos")
    @classmethod
    def sensible(cls, value: int) -> int:
        if value == 0 or abs(value) > LIMIT:
            raise ValueError("amount must be a non-zero number of nano-USD")
        return value


class Wallet(BaseModel):
    assistant_id: UUID
    name: str
    balance_nanos: int
    held_nanos: int
    spent_nanos: int


class Call(BaseModel):
    id: UUID
    assistant_name: str | None
    purpose: str
    model: str
    status: str
    cost_nanos: int | None
    created_at: datetime


class CreditOverview(BaseModel):
    credit_nanos: int
    balance_nanos: int
    allocated_nanos: int
    unallocated_nanos: int
    assistants: list[Wallet]
    recent: list[Call]
