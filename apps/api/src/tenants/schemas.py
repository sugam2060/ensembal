from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl

from auth.schemas import AccountRole


class TenantCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    website_url: HttpUrl | None = None


class TenantSummary(BaseModel):
    id: UUID
    name: str
    role: AccountRole


class TenantDetail(TenantSummary):
    website_url: str | None
