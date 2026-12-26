from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints

from core.schemas import Input

# Postgres cannot store NUL in text, so refuse it here with a 422.
NO_NUL = r"^[^\x00]*$"


class HistoryTurn(Input):
    role: Literal["user", "assistant"]
    text: str = Field(min_length=1, max_length=8000, pattern=NO_NUL)


class ChatRequest(Input):
    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000, pattern=NO_NUL)
    ]
    history: list[HistoryTurn] = Field(default_factory=list, max_length=10)


class CitationInfo(BaseModel):
    number: int
    chunk_id: UUID
    title: str
    page: int | None
    content: str


class ChatResponse(BaseModel):
    text: str
    refusal: str | None
    citations: list[CitationInfo]
    searches: int
    cost_nanos: int
    credit_nanos: int
