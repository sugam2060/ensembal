from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

# Postgres cannot store NUL in text, so refuse it here with a 422.
NO_NUL = r"^[^\x00]*$"
Position = Literal["left", "right"]


class Input(BaseModel):
    """Unknown fields are an error: nothing such as raw CSS or temperature slips through."""

    model_config = ConfigDict(extra="forbid")


class Theme(Input):
    """Validated values only. Raw CSS could load remote content inside the widget."""

    primary_color: str = Field(default="#5e6ad2", pattern=r"^#[0-9a-fA-F]{6}$")


class Tuning(Input):
    """No temperature or top_p: the answer model rejects them."""

    retrieval_top_k: int = Field(default=20, ge=1, le=100)
    rerank_top_n: int = Field(default=5, ge=1, le=20)
    effort: Literal["low", "medium", "high"] = "medium"
    # Includes the model's thinking, which counts toward max_tokens.
    max_answer_tokens: int = Field(default=2048, ge=1024, le=8192)

    @model_validator(mode="after")
    def rerank_within_retrieved(self) -> Self:
        if self.rerank_top_n > self.retrieval_top_k:
            raise ValueError("rerank_top_n cannot exceed retrieval_top_k")
        return self


class WorkspaceCreate(Input):
    name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200, pattern=NO_NUL)
    ]
    instructions: str = Field(default="", max_length=20000, pattern=NO_NUL)
    # A model_id from the catalogue. Left out, the configured default is used.
    model: str | None = Field(default=None, max_length=100, pattern=NO_NUL)
    greeting: str = Field(default="", max_length=500, pattern=NO_NUL)
    position: Position = "right"
    theme: Theme = Field(default_factory=Theme)
    tuning: Tuning = Field(default_factory=Tuning)


class WorkspaceSummary(BaseModel):
    id: UUID
    name: str
    can_edit: bool


class Draft(BaseModel):
    number: int
    instructions: str
    model: str
    tuning: Tuning


class WorkspaceDetail(WorkspaceSummary):
    greeting: str
    position: Position
    theme: Theme
    draft: Draft | None
