from uuid import UUID

from sqlmodel.ext.asyncio.session import AsyncSession

from database.schema import Assistant, AssistantMember, Membership


async def find_membership(
    session: AsyncSession, tenant_id: UUID, user_id: str
) -> Membership | None:
    return await session.get(Membership, (tenant_id, user_id))


async def assistant_exists(session: AsyncSession, assistant_id: UUID) -> bool:
    return await session.get(Assistant, assistant_id) is not None  # RLS limits this to the tenant


async def find_workspace_role(
    session: AsyncSession, assistant_id: UUID, user_id: str
) -> str | None:
    row = await session.get(AssistantMember, (assistant_id, user_id))
    return row.role if row else None
