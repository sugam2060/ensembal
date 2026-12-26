"""The parts of evaluation that are plain code."""

from uuid import uuid4

import pytest

from evals.gate import Gate, failures
from evals.generator import Item, Quote, checked
from evals.metrics import recall_and_rank
from retrieval.service import Sample

GATE = Gate(min_cases=20, min_pass_rate=0.85, max_drop=0.05)


def marks(passed: int, failed: int, *, critical_failed: int = 0) -> list[tuple[bool, bool]]:
    plain = [(True, False)] * passed + [(False, False)] * (failed - critical_failed)
    return plain + [(False, True)] * critical_failed


def test_the_gate_passes_at_the_line() -> None:
    assert failures(GATE, marks(17, 3)) == []
    assert failures(GATE, marks(18, 2), baseline_rate=0.95) == []


@pytest.mark.parametrize(
    ("results", "baseline", "words"),
    [
        (marks(19, 0), None, "needs 20"),
        (marks(16, 4), None, "under 85%"),
        (marks(19, 1, critical_failed=1), None, "must-pass"),
        (marks(18, 2), 0.96, "fell from"),
    ],
)
def test_the_gate_says_why_not(
    results: list[tuple[bool, bool]], baseline: float | None, words: str
) -> None:
    reasons = failures(GATE, results, baseline)

    assert len(reasons) == 1 and words in reasons[0]


def test_quotes_are_found_whatever_the_spacing() -> None:
    passages = ["Nothing here.", "Refunds  take\na week."]

    assert recall_and_rank(["refunds take a week.", "never written"], passages) == (0.5, 0.5)


SAMPLES = [Sample(uuid4(), "text", "Refunds take a week."), Sample(uuid4(), "text", "Call us.")]


def item(category: str, *quotes: tuple[int, str], answer: str | None = "A week.") -> Item:
    return Item(
        category=category,
        question="q?",
        reference_answer=answer,
        quotes=[Quote(passage=p, quote=q) for p, q in quotes],
    )


@pytest.mark.parametrize(
    ("made", "suite"),
    [
        (item("paraphrase", (1, "Refunds take a month.")), "agent"),  # invented
        (item("paraphrase", (2, "Refunds take a week.")), "agent"),  # wrong passage
        (item("paraphrase", (9, "Call us.")), "agent"),
        (item("paraphrase"), "agent"),
        (item("paraphrase", (1, "Refunds"), answer=None), "agent"),
        (item("two_passages", (1, "Refunds take a week.")), "agent"),
        (item("off_topic"), "rag"),  # retrieval cannot refuse
        (item("made_up", (2, "Call us.")), "agent"),
    ],
)
def test_a_generated_case_that_cannot_be_trusted_is_dropped(made: Item, suite: str) -> None:
    assert checked(made, SAMPLES, suite) is None  # type: ignore[arg-type]


def test_an_unanswerable_case_keeps_no_answer_or_source() -> None:
    usable = checked(item("off_topic", (1, "Refunds")), SAMPLES, "agent")

    assert usable is not None and usable.sources == []
    assert usable.draft.expected == "cannot_answer" and usable.draft.reference_answer is None
