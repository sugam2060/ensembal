from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, StringConstraints

from core.schemas import Input

# Postgres cannot store NUL in text, so refuse it here with a 422.
NO_NUL = r"^[^\x00]*$"


class SearchRequest(Input):
    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000, pattern=NO_NUL)
    ]


class PassageInfo(BaseModel):
    chunk_id: UUID
    title: str
    page: int | None
    heading: str | None
    kind: str
    content: str
    vector_rank: int | None
    keyword_rank: int | None
    score: float


class SearchResponse(BaseModel):
    passages: list[PassageInfo]
    cost_nanos: int
    credit_nanos: int  # what one credit is worth, to show the cost in credits
