"""May the draft be published? Both suites' latest runs must pass on what is there now."""

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from sqlmodel.ext.asyncio.session import AsyncSession

from database.schema import AssistantVersion
from evals import repository
from evals.gate import Gate, failures
from evals.runner import approved_cases, compared_with_published, current_gate, test_set_hash
from workspaces.schemas import Tuning

SUITES = ("rag", "agent")


@dataclass(frozen=True)
class SuiteCheck:
    suite: str
    problems: list[str]  # empty when this suite allows publishing


async def readiness(
    session: AsyncSession, draft: AssistantVersion, document_versions: Sequence[UUID]
) -> list[SuiteCheck]:
    """Against exactly these documents, which are the ones publishing would freeze."""
    documents = {str(v) for v in document_versions}
    return [
        SuiteCheck(suite, await _problems(session, draft, suite, documents)) for suite in SUITES
    ]


async def _problems(
    session: AsyncSession, draft: AssistantVersion, suite: str, documents: set[str]
) -> list[str]:
    assert draft.id is not None
    gate: Gate = current_gate()
    run = await repository.latest_completed(session, draft.id, suite)
    if run is None:
        return ["run the evals on this draft"]

    cases, quotes = await approved_cases(session, draft.assistant_id, suite)
    used = run.config
    stale = []
    if run.test_set_hash != test_set_hash(cases, quotes):
        stale.append("the approved questions changed since the last run")
    if (used.get("model"), used.get("instructions"), used.get("tuning")) != (
        draft.model,
        draft.instructions,
        Tuning.model_validate(draft.retrieval_settings).model_dump(),
    ):
        stale.append("the assistant's settings changed since the last run")
    if set(used.get("documents", [])) != documents:
        stale.append("the documents changed since the last run")
    if stale:
        return stale

    results = await repository.results_of(session, _id(run.id))
    compared, _ = await compared_with_published(session, run, results)
    marks = [(bool(r.passed), bool(r.case_snapshot["critical"])) for r in results]
    reasons = failures(gate, marks, compared)
    # The database checks the run's own verdict, which used the rules of its day.
    if not reasons and not run.gate_passed:
        reasons = ["the publish rules changed since the last run"]
    return reasons


def _id(value: UUID | None) -> UUID:
    assert value is not None
    return value
