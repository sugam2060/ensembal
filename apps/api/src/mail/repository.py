"""The database side of email, all through the functions of migration 0007."""

import json
from typing import Any
from uuid import UUID

from sqlalchemy import Result, text
from sqlmodel.ext.asyncio.session import AsyncSession


async def execute(session: AsyncSession, sql: str, **params: object) -> Result[Any]:
    connection = await session.connection()
    return await connection.execute(text(sql), params)


async def queue(session: AsyncSession, to: str, template: str, data: dict[str, Any]) -> UUID:
    result = await execute(
        session,
        "SELECT queue_email(:to, :template, CAST(:data AS jsonb))",
        to=to,
        template=template,
        data=json.dumps(data),
    )
    return UUID(str(result.scalar_one()))


async def to_send(session: AsyncSession, email_id: UUID) -> tuple[str, str, dict[str, Any]] | None:
    """(recipient, template, values), or None if it is no longer waiting."""
    result = await execute(
        session, "SELECT recipient, template, data FROM email_to_send(:id)", id=email_id
    )
    row = result.first()
    return (row.recipient, row.template, row.data) if row else None


async def record_attempt(
    session: AsyncSession, email_id: UUID, status: str, error: str | None
) -> None:
    await execute(
        session,
        "SELECT record_email_attempt(:id, :status, :error)",
        id=email_id,
        status=status,
        error=error,
    )


async def purge(session: AsyncSession) -> None:
    await execute(session, "SELECT purge_emails()")
