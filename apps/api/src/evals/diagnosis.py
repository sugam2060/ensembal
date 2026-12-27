"""Why a case failed, in plain code, and the guard on suggested instructions."""

from collections.abc import Sequence
from typing import Literal

from database.schema import EvalResult
from evals.metrics import normalised

Cause = Literal[
    "did_not_run",
    "passage_missed",
    "refused",
    "answered_instead_of_refusing",
    "wrong_answer",
    "unsupported_claims",
]

# A shorter answer, such as "Yes." or "A week.", says too little to give the test away.
MIN_LEAK = 16


def cause(suite: str, result: EvalResult) -> Cause | None:
    """None when it passed."""
    if result.outcome == "error":
        return "did_not_run"
    if result.passed:
        return None
    if suite == "rag":
        return "passage_missed"
    if result.case_snapshot["expected"] == "cannot_answer":
        return "answered_instead_of_refusing"
    missed = result.recall_at_k is not None and result.recall_at_k < 1
    if result.outcome == "cannot_answer":
        return "passage_missed" if missed else "refused"
    if result.answer_correct is False:
        return "passage_missed" if missed else "wrong_answer"
    return "unsupported_claims"


def could_not_run(error: Exception) -> str:
    """A sentence for people, from the error's type only: its text can hold document text."""
    source = error.__cause__ or error  # the agent wraps what the provider raised
    name = type(source).__name__
    if "Timeout" in name:
        return "The model took too long to answer. Try the case again."
    if "RateLimit" in name:
        return "The model provider refused: too many requests. Wait a minute and try again."
    if name == "UnreadableReply":
        return "The judge's reply could not be read. Try again, or choose another judge model."
    return "This case could not be run. Try it again."


def teaches_the_test(suggested: str, current: str, cases: Sequence[tuple[str, str]]) -> bool:
    """Whether new instructions carry a test question or its expected answer.

    Each case is (question, expected answer). Teaching those would pass the gate
    without making the assistant any better for a visitor.
    """
    new, old = normalised(suggested), normalised(current)
    for question, answer in cases:
        parts = [question, answer, *answer.split(". ")]
        for part in (normalised(p).rstrip(".?!") for p in parts):
            if len(part) >= MIN_LEAK and part in new and part not in old:
                return True
    return False
