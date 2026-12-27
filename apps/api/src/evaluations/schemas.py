from typing import Self
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from core.schemas import Input
from evals.schemas import MAX_CASES, MAX_PER_REQUEST, CaseDraft, CaseInfo, Suite
from workspaces.schemas import AnswerTuning


class CaseRequest(CaseDraft, Input):
    @model_validator(mode="after")
    def no_nul(self) -> Self:  # Postgres cannot store NUL in text
        if "\x00" in self.question + (self.reference_answer or ""):
            raise ValueError("remove the unreadable characters")
        return self


class ImproveRequest(CaseRequest):
    model: str | None = None  # the draft's when not given


class ApproveRequest(Input):
    case_ids: list[UUID] = Field(min_length=1, max_length=MAX_CASES)


class GenerateRequest(Input):
    suite: Suite
    count: int = Field(ge=1, le=MAX_PER_REQUEST)
    model: str | None = None


class RunRequest(Input):
    suite: Suite
    judge_model: str | None = None


class ApplyRequest(Input):
    """The suggestion as the person left it, which they may have edited."""

    instructions: str = Field(max_length=20000, pattern=r"^[^\x00]*$")
    tuning: AnswerTuning


class LabelRequest(Input):
    agrees: bool | None


class CaseList(BaseModel):
    cases: list[CaseInfo]
    max_cases: int = MAX_CASES
    max_per_request: int = MAX_PER_REQUEST


class Approved(BaseModel):
    approved: int


class Estimate(BaseModel):
    model: str
    judge_model: str
    cases: int  # approved ones, which a run would use
    run_nanos: int
    generation_nanos: int  # for the number of cases asked about
    available_nanos: int
    credit_nanos: int
