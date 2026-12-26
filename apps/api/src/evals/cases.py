"""Writing, approving and removing test cases."""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import cast
from uuid import UUID

from sqlmodel.ext.asyncio.session import AsyncSession

from core.errors import ConflictError, NotFoundError
from database.schema import EvalCase, EvalCaseSource
from evals import repository
from evals.schemas import (
    MAX_CASES,
    CaseDraft,
    CaseInfo,
    Expected,
    SourceInfo,
    Suite,
)


def case_info(case: EvalCase, sources: Sequence[EvalCaseSource]) -> CaseInfo:
    assert case.id is not None
    return CaseInfo(
        id=case.id,
        suite=cast(Suite, case.suite),
        question=case.question,
        expected=cast(Expected, case.expected),
        reference_answer=case.reference_answer,
        critical=bool(case.critical),
        status=case.status or "draft",
        origin=case.origin,
        category=case.category,
        sources=[SourceInfo(document_id=s.document_id, quote=s.quote) for s in sources],
    )


async def room_for(session: AsyncSession, assistant_id: UUID, suite: str) -> int:
    """How many more cases fit. Locks the assistant until the transaction ends."""
    if await repository.lock_assistant(session, assistant_id) is None:
        raise NotFoundError("assistant not found")
    return MAX_CASES - len(await repository.cases_of(session, assistant_id, suite))


class CaseService:
    async def list(self, session: AsyncSession, assistant_id: UUID, suite: Suite) -> list[CaseInfo]:
        cases = await repository.cases_of(session, assistant_id, suite)
        sources = await repository.sources_of(session, [c.id for c in cases if c.id])
        return [case_info(c, sources.get(c.id, [])) for c in cases]

    async def create(
        self,
        session: AsyncSession,
        tenant_id: UUID,
        assistant_id: UUID,
        draft: CaseDraft,
        user_id: str,
    ) -> CaseInfo:
        """A person wrote it, so it is approved."""
        if await room_for(session, assistant_id, draft.suite) < 1:
            raise ConflictError(f"at most {MAX_CASES} cases, remove one first")
        case = EvalCase(
            tenant_id=tenant_id,
            assistant_id=assistant_id,
            origin="manual",
            status="approved",
            approved_by=user_id,
            approved_at=datetime.now(UTC),
            **draft.model_dump(),
        )
        session.add(case)
        await session.commit()
        return case_info(case, [])

    async def update(
        self, session: AsyncSession, assistant_id: UUID, case_id: UUID, draft: CaseDraft
    ) -> CaseInfo:
        case = await repository.case_of(session, assistant_id, case_id)
        if case is None or case.suite != draft.suite:
            raise NotFoundError("test case not found")
        for field, value in draft.model_dump(exclude={"suite"}).items():
            setattr(case, field, value)
        sources = await repository.sources_of(session, [case_id])
        await session.commit()
        return case_info(case, sources.get(case_id, []))

    async def approve(
        self, session: AsyncSession, assistant_id: UUID, case_ids: Sequence[UUID], user_id: str
    ) -> int:
        approved = 0
        for case_id in case_ids:
            case = await repository.case_of(session, assistant_id, case_id)
            if case is None:
                raise NotFoundError("test case not found")
            if case.status == "draft":
                case.status, case.approved_by = "approved", user_id
                case.approved_at = datetime.now(UTC)
                approved += 1
        await session.commit()
        return approved

    async def archive(self, session: AsyncSession, assistant_id: UUID, case_id: UUID) -> None:
        """Kept, because past results point at it."""
        case = await repository.case_of(session, assistant_id, case_id)
        if case is None:
            raise NotFoundError("test case not found")
        case.status = "archived"
        await session.commit()

    async def forget_document(
        self, session: AsyncSession, assistant_id: UUID, document_id: UUID
    ) -> None:
        """Part of deleting a document, before it is marked deleted; the caller commits."""
        # Waits for cases being saved from it, and makes later ones see it is gone.
        await repository.lock_assistant(session, assistant_id)
        await repository.forget_document(session, document_id)
