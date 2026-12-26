from collections.abc import Sequence
from uuid import UUID

from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from database.schema import Assistant, AssistantMember, AssistantVersion


async def all_workspaces(session: AsyncSession) -> Sequence[Assistant]:
    return (await session.exec(select(Assistant).order_by(Assistant.name))).all()


async def assigned_workspaces(
    session: AsyncSession, user_id: str
) -> Sequence[tuple[Assistant, str]]:
    query = (
        select(Assistant, AssistantMember.role)
        .join(AssistantMember, col(AssistantMember.assistant_id) == col(Assistant.id))
        .where(AssistantMember.user_id == user_id)
        .order_by(Assistant.name)
    )
    return (await session.exec(query)).all()


async def draft_of(session: AsyncSession, assistant_id: UUID) -> AssistantVersion | None:
    query = select(AssistantVersion).where(
        AssistantVersion.assistant_id == assistant_id, AssistantVersion.status == "draft"
    )
    return (await session.exec(query)).first()


async def assistant_of(
    session: AsyncSession, assistant_id: UUID, *, hold: bool = False
) -> Assistant | None:
    """`hold` locks it, so its draft cannot be changed and published at once."""
    query = select(Assistant).where(col(Assistant.id) == assistant_id)
    if hold:
        query = query.with_for_update(key_share=True).execution_options(populate_existing=True)
    return (await session.exec(query)).first()


async def frozen_versions(session: AsyncSession, assistant_id: UUID) -> Sequence[AssistantVersion]:
    query = (
        select(AssistantVersion)
        .where(AssistantVersion.assistant_id == assistant_id, AssistantVersion.status == "frozen")
        .order_by(col(AssistantVersion.number).desc())
    )
    return (await session.exec(query)).all()
