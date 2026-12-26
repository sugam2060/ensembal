from collections.abc import Sequence
from uuid import UUID

from sqlmodel import col, delete, select
from sqlmodel.ext.asyncio.session import AsyncSession

from database.schema import AssistantMember, Membership


async def all_members(session: AsyncSession) -> Sequence[Membership]:
    return (await session.exec(select(Membership).order_by(Membership.email))).all()


async def workspace_members(
    session: AsyncSession, assistant_id: UUID
) -> Sequence[tuple[Membership, str]]:
    query = (
        select(Membership, AssistantMember.role)
        .join(AssistantMember, col(AssistantMember.user_id) == col(Membership.user_id))
        .where(AssistantMember.assistant_id == assistant_id)
        .order_by(Membership.email)
    )
    return (await session.exec(query)).all()


async def remove_workspace_roles(session: AsyncSession, user_id: str) -> None:
    await session.exec(delete(AssistantMember).where(col(AssistantMember.user_id) == user_id))
