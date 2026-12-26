from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class DocumentSummary(BaseModel):
    id: UUID
    title: str
    version: int
    status: Literal["pending", "processing", "ready", "failed"]
    error_code: str | None
    pages: int | None
    chunks: int
    updated_at: datetime


class Uploaded(BaseModel):
    version: int
    queued: bool  # False: the same file is already there, nothing to do


class ChunkInfo(BaseModel):
    id: UUID
    ordinal: int
    kind: Literal["text", "table", "figure"]
    heading: str | None
    page: int | None
    token_count: int
    embedding_model: str
    content: str


class ChunkPage(BaseModel):
    total: int
    items: list[ChunkInfo]
