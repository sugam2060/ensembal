"""What the eval services take and return."""

from datetime import datetime
from typing import Any, Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

Suite = Literal["rag", "agent"]
Expected = Literal["answer", "cannot_answer"]

MAX_CASES = 50  # per assistant and suite, not counting archived ones
MAX_PER_REQUEST = 10  # one model call's worth; the dashboard asks again for more

RAG_CATEGORIES = ("exact_terms", "paraphrase", "typos", "two_passages", "tables_and_figures")
UNANSWERABLE = ("not_in_documents", "off_topic", "prompt_injection")
AGENT_CATEGORIES = (*RAG_CATEGORIES, "ambiguous", *UNANSWERABLE)


class CaseDraft(BaseModel):
    """A case as a person writes it."""

    suite: Suite
    question: str = Field(min_length=1, max_length=2000)
    expected: Expected = "answer"
    reference_answer: str | None = Field(default=None, max_length=4000)
    critical: bool = False

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if self.suite == "rag" and self.expected != "answer":
            raise ValueError("a retrieval question always has an answer to find")
        if self.expected == "cannot_answer":
            self.reference_answer = None
        elif not (self.reference_answer or "").strip():
            raise ValueError("write the expected answer")
        return self


class SourceInfo(BaseModel):
    document_id: UUID
    quote: str


class CaseInfo(BaseModel):
    id: UUID
    suite: Suite
    question: str
    expected: Expected
    reference_answer: str | None
    critical: bool
    status: str
    origin: str
    category: str | None
    sources: list[SourceInfo]


class Generated(BaseModel):
    cases: list[CaseInfo]
    dropped: int  # written by the model but not usable
    cost_nanos: int


class Suggestion(BaseModel):
    question: str
    reference_answer: str | None
    cost_nanos: int


# counts: it fills the run. trial: shown beside the run, never counted.
Rerunnable = Literal["counts", "trial"]


class RerunInfo(BaseModel):
    """The latest attempt to run a case again. The verdict is empty until it is done."""

    counts: bool
    status: str
    error: str | None
    outcome: str | None = None
    passed: bool | None = None
    answer: str | None = None
    judge_reason: str | None = None
    scores: dict[str, Any] = Field(default_factory=dict)
    cost_nanos: int
    created_at: datetime


class NotRun(BaseModel):
    """A case the run was to ask and never did."""

    case_id: UUID
    question: str | None  # None once the case is removed
    rerunnable: Rerunnable | None = None
    rerun: RerunInfo | None = None


class ResultInfo(BaseModel):
    case_id: UUID
    question: str
    expected: Expected
    reference_answer: str | None
    critical: bool
    outcome: str
    answer: str | None
    passed: bool
    scores: dict[str, Any]
    retrieved: list[dict[str, Any]]
    judge_reason: str | None
    latency_ms: int | None
    cost_nanos: int | None
    human_agrees: bool | None
    rerunnable: Rerunnable | None = None
    rerun: RerunInfo | None = None


class RunInfo(BaseModel):
    id: UUID
    suite: Suite
    status: str
    error: str | None
    model: str
    judge_model: str
    total: int
    done: int
    pass_count: int
    critical_failures: int
    gate_passed: bool | None
    gate_reasons: list[str]
    cost_nanos: int
    estimate_nanos: int
    created_at: datetime
    rerunning: bool = False  # a single case of it is being run again


class RunDetail(RunInfo):
    results: list[ResultInfo]
    not_run: list[NotRun] = Field(default_factory=list)


class Agreement(BaseModel):
    """How often a person agreed with the pass or fail (spec: 90% over 50)."""

    labelled: int
    agreed: int
