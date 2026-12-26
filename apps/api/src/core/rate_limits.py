"""Counts uses in a time window, in Postgres, so every process sees the same count."""

from typing import Literal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession

from core.errors import TooManyRequestsError

Window = Literal["minute", "hour"]


async def count_hit(session: AsyncSession, bucket: str, window: Window = "hour") -> int:
    """Count one use in the current window and return the total, in one statement."""
    connection = await session.connection()
    result = await connection.execute(
        text(
            "INSERT INTO rate_limits (bucket, window_start) "
            "VALUES (:bucket, date_trunc(:window, now())) "
            "ON CONFLICT (bucket, window_start) DO UPDATE SET hits = rate_limits.hits + 1 "
            "RETURNING hits"
        ),
        {"bucket": bucket, "window": window},
    )
    return int(result.scalar_one())


async def limit(
    sessions: async_sessionmaker[AsyncSession], *rules: tuple[str, int, Window]
) -> None:
    """Each rule is (bucket, most, window), the narrowest first. Committed.

    Counting stops at the first one exceeded, so a refused request never uses up a
    bucket that other people share.
    """
    async with sessions() as session:
        over = False
        for bucket, most, window in rules:
            over = await count_hit(session, bucket, window) > most
            if over:
                break
        await session.commit()
    if over:
        raise TooManyRequestsError("too many requests, wait a moment and try again")


async def forget_old(session: AsyncSession) -> None:
    connection = await session.connection()
    await connection.execute(
        text("DELETE FROM rate_limits WHERE window_start < now() - interval '2 days'")
    )
