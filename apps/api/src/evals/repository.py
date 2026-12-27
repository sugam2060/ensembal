"""Queries for cases, runs and results. Row-level security separates accounts."""

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from database.schema import (
    Assistant,
    AssistantVersion,
    EvalAdvice,
    EvalCase,
    EvalCaseSource,
    EvalRerun,
    EvalResult,
    EvalRun,
)


async def lock_assistant(session: AsyncSession, assistant_id: UUID) -> Assistant | None:
    """So that two requests cannot both pass a limit."""
    query = (
        select(Assistant)
        .where(col(Assistant.id) == assistant_id)
        .with_for_update(key_share=True)  # does not hold up rows that only refer to it
    )
    return (await session.exec(query)).first()


def _live(assistant_id: UUID, suite: str) -> Any:
    return select(EvalCase).where(
        col(EvalCase.assistant_id) == assistant_id,
        col(EvalCase.suite) == suite,
        col(EvalCase.status) != "archived",
    )


async def cases_of(session: AsyncSession, assistant_id: UUID, suite: str) -> list[EvalCase]:
    query = _live(assistant_id, suite).order_by(col(EvalCase.created_at), col(EvalCase.id))
    return list((await session.exec(query)).all())


async def case_of(session: AsyncSession, assistant_id: UUID, case_id: UUID) -> EvalCase | None:
    case = await session.get(EvalCase, case_id)
    if case is None or case.assistant_id != assistant_id or case.status == "archived":
        return None
    return case


async def sources_of(
    session: AsyncSession, case_ids: Sequence[UUID]
) -> dict[UUID, list[EvalCaseSource]]:
    query = select(EvalCaseSource).where(col(EvalCaseSource.case_id).in_(case_ids))
    found: dict[UUID, list[EvalCaseSource]] = {}
    for source in (await session.exec(query)).all():
        found.setdefault(source.case_id, []).append(source)
    return found


async def forget_document(session: AsyncSession, document_id: UUID) -> None:
    """Its quotes go, and the questions made from it stop counting."""
    made_from = select(EvalCaseSource.case_id).where(col(EvalCaseSource.document_id) == document_id)
    cases = await session.exec(select(EvalCase).where(col(EvalCase.id).in_(made_from)))
    for case in cases.all():
        case.status = "archived"
    await session.exec(delete(EvalCaseSource).where(col(EvalCaseSource.document_id) == document_id))


async def runs_of(session: AsyncSession, assistant_id: UUID, suite: str) -> list[EvalRun]:
    query = (
        select(EvalRun)
        .where(col(EvalRun.assistant_id) == assistant_id, col(EvalRun.suite) == suite)
        .order_by(col(EvalRun.created_at).desc())
        .limit(20)
    )
    return list((await session.exec(query)).all())


async def run_of(session: AsyncSession, assistant_id: UUID, run_id: UUID) -> EvalRun | None:
    run = await session.get(EvalRun, run_id)
    return run if run is not None and run.assistant_id == assistant_id else None


async def active_run(session: AsyncSession, assistant_id: UUID, suite: str) -> bool:
    query = select(EvalRun.id).where(
        col(EvalRun.assistant_id) == assistant_id,
        col(EvalRun.suite) == suite,
        col(EvalRun.status).in_(("queued", "running")),
    )
    return (await session.exec(query.limit(1))).first() is not None


async def published_run(session: AsyncSession, version_id: UUID, suite: str) -> EvalRun | None:
    """The run the version was published on: not one that finished after it was frozen."""
    query = (
        select(EvalRun)
        .join(AssistantVersion, col(AssistantVersion.id) == col(EvalRun.assistant_version_id))
        .where(
            col(EvalRun.assistant_version_id) == version_id,
            col(EvalRun.suite) == suite,
            col(EvalRun.status) == "completed",
            col(EvalRun.finished_at) <= col(AssistantVersion.frozen_at),
        )
        .order_by(col(EvalRun.created_at).desc())
    )
    return (await session.exec(query.limit(1))).first()


async def latest_completed(session: AsyncSession, version_id: UUID, suite: str) -> EvalRun | None:
    query = (
        select(EvalRun)
        .where(
            col(EvalRun.assistant_version_id) == version_id,
            col(EvalRun.suite) == suite,
            col(EvalRun.status) == "completed",
        )
        .order_by(col(EvalRun.created_at).desc())
    )
    return (await session.exec(query.limit(1))).first()


async def results_of(session: AsyncSession, run_id: UUID) -> list[EvalResult]:
    query = select(EvalResult).where(col(EvalResult.run_id) == run_id)
    return list((await session.exec(query)).all())


async def totals(
    session: AsyncSession, run_ids: Sequence[UUID]
) -> dict[UUID, tuple[int, int, int]]:
    """Per run: results, passes and cost."""
    query = (
        select(
            col(EvalResult.run_id),
            func.count(),
            func.count().filter(col(EvalResult.passed)),
            func.coalesce(func.sum(col(EvalResult.cost_nanos)), 0),
        )
        .where(col(EvalResult.run_id).in_(run_ids), col(EvalResult.outcome) != "error")
        .group_by(col(EvalResult.run_id))
    )
    return {row[0]: (row[1], row[2], int(row[3])) for row in (await session.exec(query)).all()}


async def agreement(session: AsyncSession, assistant_id: UUID, suite: str) -> tuple[int, int]:
    query = (
        select(func.count(), func.count().filter(col(EvalResult.human_agrees).is_(True)))
        .select_from(EvalResult)
        .join(EvalRun, col(EvalRun.id) == col(EvalResult.run_id))
        .where(
            col(EvalRun.assistant_id) == assistant_id,
            col(EvalRun.suite) == suite,
            col(EvalResult.human_agrees).is_not(None),
        )
    )
    labelled, agreed = (await session.exec(query)).one()
    return labelled, agreed


async def reruns_of(session: AsyncSession, run_id: UUID) -> dict[UUID, EvalRerun]:
    query = select(EvalRerun).where(col(EvalRerun.run_id) == run_id)
    return {r.case_id: r for r in (await session.exec(query)).all()}


def _pending() -> Any:
    return select(EvalRerun.run_id).where(col(EvalRerun.status).in_(("queued", "running")))


async def rerunning(session: AsyncSession, run_ids: Sequence[UUID]) -> set[UUID]:
    """Which of these runs have a case being run again."""
    query = _pending().where(col(EvalRerun.run_id).in_(run_ids))
    return set((await session.exec(query)).all())


async def active_rerun(session: AsyncSession, assistant_id: UUID, suite: str) -> bool:
    query = _pending().join(EvalRun, col(EvalRun.id) == col(EvalRerun.run_id))
    query = query.where(col(EvalRun.assistant_id) == assistant_id, col(EvalRun.suite) == suite)
    return (await session.exec(query.limit(1))).first() is not None


async def analysing(session: AsyncSession, run_ids: Sequence[UUID]) -> set[UUID]:
    """Which of these runs have their failures being analysed."""
    query = select(EvalAdvice.run_id).where(
        col(EvalAdvice.run_id).in_(run_ids), col(EvalAdvice.status).in_(("queued", "running"))
    )
    return set((await session.exec(query)).all())
