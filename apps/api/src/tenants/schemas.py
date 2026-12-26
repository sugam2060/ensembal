from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, HttpUrl, StringConstraints

from auth.schemas import AccountRole

# Postgres cannot store NUL in text, so refuse it here with a 422.
OrganizationName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200, pattern=r"^[^\x00]*$"),
]


class TenantCreate(BaseModel):
    name: OrganizationName
    website_url: HttpUrl | None = None


class TenantUpdate(BaseModel):
    """Both fields are sent, so leaving one out cannot clear it by accident."""

    name: OrganizationName
    website_url: HttpUrl | None


class TenantSummary(BaseModel):
    id: UUID
    name: str
    role: AccountRole


class TenantDetail(TenantSummary):
    website_url: str | None
