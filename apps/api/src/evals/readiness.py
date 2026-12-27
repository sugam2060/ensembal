"""May the draft be published? Each suite must have been run; what it found is advice."""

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
    problems: list[str]  # what stops publishing: the suite has not been run
    warnings: list[str]  # what the person publishing should know, and may ignore


async def readiness(
    session: AsyncSession, draft: AssistantVersion, document_versions: Sequence[UUID]
) -> list[SuiteCheck]:
    """Against exactly these documents, which are the ones publishing would freeze."""
    documents = {str(v) for v in document_versions}
    return [await _check(session, draft, suite, documents) for suite in SUITES]


async def _check(
    session: AsyncSession, draft: AssistantVersion, suite: str, documents: set[str]
) -> SuiteCheck:
    assert draft.id is not None
    gate: Gate = current_gate()
    run = await repository.latest_completed(session, draft.id, suite)
    if run is None:
        return SuiteCheck(suite, ["run the evals on this draft"], [])

    cases, quotes = await approved_cases(session, draft.assistant_id, suite)
    used = run.config
    warnings = []
    if run.test_set_hash != test_set_hash(cases, quotes):
        warnings.append("the approved questions changed since the last run")
    if (used.get("model"), used.get("instructions"), used.get("tuning")) != (
        draft.model,
        draft.instructions,
        Tuning.model_validate(draft.retrieval_settings).model_dump(),
    ):
        warnings.append("the assistant's settings changed since the last run")
    if set(used.get("documents", [])) != documents:
        warnings.append("the documents changed since the last run")

    results = await repository.results_of(session, _id(run.id))
    compared, _ = await compared_with_published(session, run, results)
    marks = [(bool(r.passed), bool(r.case_snapshot["critical"])) for r in results]
    return SuiteCheck(suite, [], warnings + failures(gate, marks, compared))


def _id(value: UUID | None) -> UUID:
    assert value is not None
    return value
