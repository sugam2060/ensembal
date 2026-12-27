from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    REAL,
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKeyConstraint,
    Index,
    LargeBinary,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from database.schema.base import (
    db_default,
    now_on_insert,
    parent_fk,
    text_field,
    timestamp,
    uuid_pk,
)


class EvalCase(SQLModel, table=True):
    __tablename__ = "eval_cases"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        parent_fk("assistant_id", "assistants"),
        CheckConstraint("expected IN ('answer', 'cannot_answer')", name="expected"),
        CheckConstraint("status IN ('draft', 'approved', 'archived')", name="status"),
        CheckConstraint("origin IN ('manual', 'generated')", name="origin"),
        CheckConstraint("suite IN ('rag', 'agent')", name="suite"),
        CheckConstraint("suite = 'agent' OR expected = 'answer'", name="rag_expected"),
        CheckConstraint(
            "status <> 'approved' OR (approved_by IS NOT NULL AND approved_at IS NOT NULL)",
            name="approval",
        ),
        CheckConstraint(
            "status <> 'approved' OR expected = 'cannot_answer' OR reference_answer IS NOT NULL",
            name="reference_answer",
        ),
        Index(None, "tenant_id", "assistant_id", "status"),
    )

    id: UUID = uuid_pk()
    tenant_id: UUID
    assistant_id: UUID
    suite: str | None = db_default("'agent'", Text)
    category: str | None = text_field(default=None)  # the kind of edge case generated
    question: str = text_field()
    expected: str = text_field()
    reference_answer: str | None = text_field(default=None)
    critical: bool | None = db_default("false", Boolean)
    status: str | None = db_default("'draft'", Text)
    origin: str = text_field()
    approved_by: str | None = text_field(default=None)
    approved_at: datetime | None = timestamp()
    created_at: datetime | None = now_on_insert()


class EvalCaseSource(SQLModel, table=True):
    """A quote, not a chunk id, so recall survives re-chunking."""

    __tablename__ = "eval_case_sources"
    __table_args__ = (
        parent_fk("case_id", "eval_cases"),
        parent_fk("document_id", "documents"),
        Index(None, "tenant_id", "case_id"),
    )

    id: UUID = uuid_pk()
    tenant_id: UUID
    case_id: UUID
    document_id: UUID
    quote: str = text_field()


class EvalRun(SQLModel, table=True):
    __tablename__ = "eval_runs"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        ForeignKeyConstraint(
            ["tenant_id", "assistant_id", "assistant_version_id"],
            [
                "assistant_versions.tenant_id",
                "assistant_versions.assistant_id",
                "assistant_versions.id",
            ],
            ondelete="CASCADE",
        ),
        parent_fk("baseline_run_id", "eval_runs", ondelete=None),
        CheckConstraint("status IN ('queued', 'running', 'completed', 'failed')", name="status"),
        CheckConstraint("gate_passed IS NULL OR status = 'completed'", name="gate_passed"),
        CheckConstraint("suite IN ('rag', 'agent')", name="suite"),
        CheckConstraint("case_count >= 0 AND pass_count >= 0", name="counts"),
        CheckConstraint("critical_failures >= 0", name="critical_failures"),
        CheckConstraint("pass_count <= case_count", name="pass_count"),
        Index(
            "eval_runs_version_idx", "tenant_id", "assistant_version_id", text("created_at DESC")
        ),
    )

    id: UUID = uuid_pk()
    tenant_id: UUID
    assistant_id: UUID
    assistant_version_id: UUID
    baseline_run_id: UUID | None = None  # published version on the same test set
    status: str | None = db_default("'queued'", Text)
    suite: str | None = db_default("'agent'", Text)
    # what the run used: cases, model, instructions, tuning, document versions
    config: dict[str, Any] = Field(default_factory=dict, sa_type=JSONB)
    error: str | None = text_field(default=None)
    test_set_hash: bytes = Field(sa_type=LargeBinary)  # equal hashes = same test set
    judge_model: str = text_field()
    thresholds: dict[str, Any] = Field(sa_type=JSONB)  # gate settings used for this run
    case_count: int | None = None
    pass_count: int | None = None
    critical_failures: int | None = None
    gate_passed: bool | None = None
    created_at: datetime | None = now_on_insert()
    finished_at: datetime | None = timestamp()


class EvalResult(SQLModel, table=True):
    __tablename__ = "eval_results"
    __table_args__ = (
        parent_fk("run_id", "eval_runs"),
        parent_fk("case_id", "eval_cases"),
        CheckConstraint("outcome IN ('answer', 'cannot_answer', 'error')", name="outcome"),
        CheckConstraint("recall_at_k BETWEEN 0 AND 1", name="recall"),
        CheckConstraint("cost_nanos >= 0", name="cost"),
    )

    tenant_id: UUID
    run_id: UUID = Field(primary_key=True)
    case_id: UUID = Field(primary_key=True)
    case_snapshot: dict[str, Any] = Field(sa_type=JSONB)  # the case as it was when judged
    outcome: str = text_field()
    answer: str | None = text_field(default=None)
    passed: bool
    answer_correct: bool | None = None
    faithful: bool | None = None
    refusal_correct: bool | None = None
    recall_at_k: float | None = Field(default=None, sa_type=REAL)
    judge_reason: str | None = text_field(default=None)
    latency_ms: int | None = None
    cost_nanos: int | None = Field(default=None, sa_type=BigInteger)
    scores: dict[str, Any] = Field(default_factory=dict, sa_type=JSONB)
    retrieved: list[dict[str, Any]] = Field(default_factory=list, sa_type=JSONB)
    human_agrees: bool | None = None  # a person checking the judge


class EvalRerun(SQLModel, table=True):
    """The latest attempt to run one case of a run again.

    It counts only if it filled a case that never ran, with the run's own settings.
    Otherwise it is a trial: kept here, away from the results the gate reads.
    """

    __tablename__ = "eval_reruns"
    __table_args__ = (
        parent_fk("run_id", "eval_runs"),
        parent_fk("case_id", "eval_cases"),
        CheckConstraint("status IN ('queued', 'running', 'done', 'failed')", name="status"),
        CheckConstraint("cost_nanos >= 0", name="cost"),
        Index(None, "tenant_id", "run_id"),
    )

    tenant_id: UUID
    run_id: UUID = Field(primary_key=True)
    case_id: UUID = Field(primary_key=True)
    counts: bool
    status: str | None = db_default("'queued'", Text)
    error: str | None = text_field(default=None)
    # the settings it was asked for: model, instructions, tuning, document versions
    config: dict[str, Any] = Field(sa_type=JSONB)
    result: dict[str, Any] | None = Field(default=None, sa_type=JSONB)  # a trial's verdict
    cost_nanos: int | None = db_default("0", BigInteger)
    created_at: datetime | None = now_on_insert()
    finished_at: datetime | None = timestamp()


class EvalAdvice(SQLModel, table=True):
    """The latest analysis of a run's failed cases. A suggestion: nothing reads it to decide."""

    __tablename__ = "eval_advice"
    __table_args__ = (
        parent_fk("run_id", "eval_runs"),
        CheckConstraint("status IN ('queued', 'running', 'done', 'failed')", name="status"),
        CheckConstraint("cost_nanos >= 0", name="cost"),
        Index(None, "tenant_id", "run_id"),
    )

    tenant_id: UUID
    run_id: UUID = Field(primary_key=True)
    status: str | None = db_default("'queued'", Text)
    error: str | None = text_field(default=None)
    content: dict[str, Any] | None = Field(default=None, sa_type=JSONB)
    # the draft's settings it was written against: it is not applied over others
    base: dict[str, Any] | None = Field(default=None, sa_type=JSONB)
    cost_nanos: int | None = db_default("0", BigInteger)
    created_at: datetime | None = now_on_insert()
    finished_at: datetime | None = timestamp()
    applied_at: datetime | None = timestamp()
