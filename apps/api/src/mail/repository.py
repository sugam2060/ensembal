"""The database side of email, all through the functions of migration 0007."""

from typing import Any
from uuid import UUID

from sqlalchemy import Result, text
from sqlmodel.ext.asyncio.session import AsyncSession


async def execute(session: AsyncSession, sql: str, **params: object) -> Result[Any]:
    connection = await session.connection()
    return await connection.execute(text(sql), params)


async def queue(session: AsyncSession, to: str, subject: str, body: str) -> UUID:
    result = await execute(
        session, "SELECT queue_email(:to, :subject, :body)", to=to, subject=subject, body=body
    )
    return UUID(str(result.scalar_one()))


async def to_send(session: AsyncSession, email_id: UUID) -> tuple[str, str, str] | None:
    """(recipient, subject, body), or None if it is no longer waiting."""
    result = await execute(
        session, "SELECT recipient, subject, body FROM email_to_send(:id)", id=email_id
    )
    row = result.first()
    return (row.recipient, row.subject, row.body) if row else None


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
