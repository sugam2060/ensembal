from typing import Any

from sqlalchemy import Row, text
from sqlmodel.ext.asyncio.session import AsyncSession


async def memberships_for_user(session: AsyncSession, user_id: str) -> list[Row[Any]]:
    """Crosses tenants, through the narrow SECURITY DEFINER function."""
    connection = await session.connection()
    result = await connection.execute(
        text("SELECT * FROM memberships_for_user(:user_id) ORDER BY tenant_name"),
        {"user_id": user_id},
    )
    return list(result.all())
