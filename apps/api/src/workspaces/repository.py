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
