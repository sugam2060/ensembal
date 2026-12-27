from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class Check(BaseModel):
    suite: str
    problems: list[str]
    warnings: list[str]


class VersionInfo(BaseModel):
    id: UUID
    number: int
    model: str
    published_at: datetime
    is_live: bool


class PublishStatus(BaseModel):
    ready: bool  # the draft may be published now
    checks: list[Check]
    live: VersionInfo | None
    versions: list[VersionInfo]  # newest first
