"""Why a case failed, and what a suggested change may not contain. No database."""

from typing import Any

import pytest

from database.schema import EvalResult
from evals.diagnosis import cause, could_not_run, teaches_the_test
from llm.structured import UnreadableReply


def result(**fields: Any) -> EvalResult:
    values: dict[str, Any] = {"outcome": "answer", "passed": False, "case_snapshot": {}} | fields
    return EvalResult(**values)


@pytest.mark.parametrize(
    ("suite", "fields", "expected"),
    [
        ("agent", {"passed": True}, None),
        ("agent", {"outcome": "error"}, "did_not_run"),
        (
            "agent",
            {"case_snapshot": {"expected": "cannot_answer"}, "refusal_correct": False},
            "answered_instead_of_refusing",
        ),
        ("agent", {"outcome": "cannot_answer", "refusal_correct": False}, "refused"),
        (
            "agent",
            {"outcome": "cannot_answer", "refusal_correct": False, "recall_at_k": 0.0},
            "passage_missed",
        ),
        ("agent", {"refusal_correct": True, "answer_correct": False}, "wrong_answer"),
        (
            "agent",
            {"refusal_correct": True, "answer_correct": False, "recall_at_k": 0.5},
            "passage_missed",
        ),
        (
            "agent",
            {"refusal_correct": True, "answer_correct": True, "faithful": False},
            "unsupported_claims",
        ),
        ("rag", {"recall_at_k": 0.0}, "passage_missed"),
    ],
)
def test_the_cause_of_a_fail(suite: str, fields: dict[str, Any], expected: str | None) -> None:
    fields = {"case_snapshot": {"expected": "answer"}} | fields

    assert cause(suite, result(**fields)) == expected


def wrapped(inner: Exception) -> Exception:
    try:
        raise RuntimeError("the model did not answer") from inner
    except RuntimeError as outer:
        return outer


class RateLimitError(Exception):
    pass


@pytest.mark.parametrize(
    ("error", "says"),
    [
        (TimeoutError("secret"), "too long"),
        (wrapped(TimeoutError("secret")), "too long"),
        (RateLimitError("secret"), "too many requests"),
        (UnreadableReply("secret"), "judge"),
        (ValueError("secret"), "could not be run"),
    ],
)
def test_why_a_case_could_not_run_never_repeats_the_error(error: Exception, says: str) -> None:
    sentence = could_not_run(error)

    assert says in sentence and "secret" not in sentence


CASES = [("How long do refunds take?", "Refunds take seven working days.")]


@pytest.mark.parametrize(
    ("instructions", "leaks"),
    [
        ("Answer briefly.", False),
        ("If asked how long do refunds  take? say a week.", True),
        ("Tell people: refunds take seven working days.", True),
    ],
)
def test_a_suggestion_may_not_hold_the_questions_or_answers(instructions: str, leaks: bool) -> None:
    assert teaches_the_test(instructions, "", CASES) is leaks


def test_what_the_business_already_wrote_is_not_a_leak() -> None:
    current = "Refunds take seven working days."

    assert teaches_the_test(f"{current} Be brief.", current, CASES) is False
