from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints, model_validator

from core.schemas import Input

Position = Literal["left", "right"]


# Postgres cannot store NUL in text, so refuse it here with a 422.
NO_NUL = r"^[^\x00]*$"


Suggestion = Annotated[str, StringConstraints(min_length=1, max_length=120, pattern=NO_NUL)]


class Theme(Input):
    """Validated values only. Raw CSS could load remote content inside the widget."""

    primary_color: str = Field(default="#5e6ad2", pattern=r"^#[0-9a-fA-F]{6}$")
    mode: Literal["auto", "light", "dark"] = "auto"
    corners: Literal["round", "soft", "square"] = "round"
    title: str = Field(default="", max_length=60, pattern=NO_NUL)  # empty is the assistant's name
    suggestions: list[Suggestion] = Field(default_factory=list, max_length=3)


class AnswerTuning(Input):
    """How a question is answered. No temperature or top_p: the answer model rejects them."""

    retrieval_top_k: int = Field(default=20, ge=1, le=100)
    rerank_top_n: int = Field(default=5, ge=1, le=20)
    # What the answer is asked to stay under. Providers only take tokens: see below.
    max_answer_words: int = Field(default=300, ge=15, le=1500)

    @model_validator(mode="after")
    def rerank_within_retrieved(self) -> Self:
        if self.rerank_top_n > self.retrieval_top_k:
            raise ValueError("rerank_top_n cannot exceed retrieval_top_k")
        return self


class Tuning(AnswerTuning):
    """All of a draft's settings."""

    # Not shown to people: how hard the model reasons is ours to decide.
    effort: Literal["low", "medium", "high"] = "medium"

    # How documents are cut up. Set when the assistant is created, and not changed after:
    # a different size would cut, and embed, every document again.
    chunk_tokens: int = Field(default=400, ge=100, le=1500)
    describe_figures: bool = True

    @property
    def max_output_tokens(self) -> int:
        """The provider's hard stop, far enough above the word limit not to cut an answer.

        A word is often more than one token, several in Nepali, and the model's
        reasoning counts too.
        """
        reasoning = {"low": 1024, "medium": 2048, "high": 4096}[self.effort]
        return self.max_answer_words * 4 + reasoning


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


class WorkspaceUpdate(Input):
    """Everything about an assistant that may change: all but how documents are processed."""

    name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200, pattern=NO_NUL)
    ]
    instructions: str = Field(max_length=20000, pattern=NO_NUL)
    model: str = Field(min_length=1, max_length=100, pattern=NO_NUL)
    greeting: str = Field(max_length=500, pattern=NO_NUL)
    position: Position
    theme: Theme
    tuning: AnswerTuning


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
