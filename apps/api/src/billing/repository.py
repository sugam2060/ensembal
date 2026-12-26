"""The credit statements. Each money check is in the WHERE of the UPDATE it guards."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row, text
from sqlmodel.ext.asyncio.session import AsyncSession


async def run(session: AsyncSession, sql: str, **values: Any) -> Sequence[Row[Any]]:
    result = await (await session.connection()).execute(text(sql), values)
    return result.all() if result.returns_rows else []


DAILY_LIMIT = 2_000_000_000  # the column's default: 200 credits
TODAY = "(now() AT TIME ZONE 'utc')::date"
SPENT_TODAY = f"CASE WHEN widget_day >= {TODAY} THEN widget_day_nanos ELSE 0 END"


async def take_hold(
    session: AsyncSession,
    tenant_id: UUID,
    assistant_id: UUID,
    amount: int,
    *,
    from_widget: bool,
) -> bool:
    """One statement: the row lock makes parallel holds queue up, so none can overspend."""
    rows = await run(
        session,
        f"""
        UPDATE assistant_credits
           SET held_nanos = held_nanos + :amount,
               widget_day = greatest(widget_day, {TODAY}),
               widget_day_nanos = {SPENT_TODAY} + CASE WHEN :widget THEN :amount ELSE 0 END
         WHERE tenant_id = :tenant_id AND assistant_id = :assistant_id
           AND balance_nanos - held_nanos >= :amount
           AND (NOT :widget OR widget_daily_limit_nanos IS NULL
                OR {SPENT_TODAY} + :amount <= widget_daily_limit_nanos)
        RETURNING assistant_id
        """,
        tenant_id=tenant_id,
        assistant_id=assistant_id,
        amount=amount,
        widget=from_widget,
    )
    return bool(rows)


async def charge_wallets(
    session: AsyncSession,
    tenant_id: UUID,
    assistant_id: UUID,
    *,
    held: int,
    cost: int,
    from_widget: bool,
    held_at: datetime,
) -> None:
    # The organization row first, everywhere both are locked, so nothing deadlocks.
    await run(
        session,
        "UPDATE credit_accounts SET balance_nanos = balance_nanos - :cost, "
        "allocated_nanos = allocated_nanos - :cost WHERE tenant_id = :tenant_id",
        tenant_id=tenant_id,
        cost=cost,
    )
    await run(
        session,
        """
        UPDATE assistant_credits
           SET balance_nanos = balance_nanos - :cost,
               held_nanos = held_nanos - :held,
               widget_day_nanos = CASE
                   WHEN :widget AND widget_day = (CAST(:held_at AS timestamptz)
                        AT TIME ZONE 'utc')::date
                   THEN greatest(widget_day_nanos - :held + :cost, 0)
                   ELSE widget_day_nanos END
         WHERE tenant_id = :tenant_id AND assistant_id = :assistant_id
        """,
        tenant_id=tenant_id,
        assistant_id=assistant_id,
        held=held,
        cost=cost,
        widget=from_widget,
        held_at=held_at,
    )


async def stale_holds(session: AsyncSession, limit: int) -> Sequence[Row[Any]]:
    return await run(session, "SELECT * FROM stale_reservations(:limit)", limit=limit)


async def reserve_for_assistant(session: AsyncSession, tenant_id: UUID, amount: int) -> bool:
    """Move credit between unallocated and allocated. False if not enough is unallocated."""
    # Cast every time: compared with a bare 0, Postgres would take the amount for a
    # 32-bit integer and refuse anything over $2.14.
    rows = await run(
        session,
        "UPDATE credit_accounts SET allocated_nanos = allocated_nanos + CAST(:amount AS bigint) "
        "WHERE tenant_id = :tenant_id AND (CAST(:amount AS bigint) < 0 "
        "OR balance_nanos - allocated_nanos >= CAST(:amount AS bigint)) RETURNING tenant_id",
        tenant_id=tenant_id,
        amount=amount,
    )
    return bool(rows)


async def add_to_wallet(
    session: AsyncSession, tenant_id: UUID, assistant_id: UUID, amount: int
) -> bool:
    """False if taking back more than the assistant has free."""
    if amount > 0:
        await run(
            session,
            "INSERT INTO assistant_credits (tenant_id, assistant_id, balance_nanos) "
            "VALUES (:tenant_id, :assistant_id, :amount) "
            "ON CONFLICT (tenant_id, assistant_id) DO UPDATE "
            "SET balance_nanos = assistant_credits.balance_nanos + :amount",
            tenant_id=tenant_id,
            assistant_id=assistant_id,
            amount=amount,
        )
        return True
    rows = await run(
        session,
        "UPDATE assistant_credits SET balance_nanos = balance_nanos + :amount "
        "WHERE tenant_id = :tenant_id AND assistant_id = :assistant_id "
        "AND balance_nanos - held_nanos >= -(CAST(:amount AS bigint)) RETURNING assistant_id",
        tenant_id=tenant_id,
        assistant_id=assistant_id,
        amount=amount,
    )
    return bool(rows)


async def assistant_wallets(session: AsyncSession) -> Sequence[Row[Any]]:
    """Every assistant of the account (RLS), funded or not."""
    return await run(
        session,
        """
        SELECT a.id, a.name,
               coalesce(c.balance_nanos, 0) AS balance_nanos,
               coalesce(c.held_nanos, 0) AS held_nanos,
               (SELECT coalesce(sum(r.actual_nanos), 0)::bigint FROM credit_reservations r
                 WHERE r.assistant_id = a.id) AS spent_nanos
          FROM assistants a
          LEFT JOIN assistant_credits c ON c.assistant_id = a.id
         ORDER BY a.created_at, a.id
        """,
    )


async def recent_calls(session: AsyncSession, limit: int) -> Sequence[Row[Any]]:
    return await run(
        session,
        """
        SELECT r.id, r.purpose, r.model, r.status, r.actual_nanos, r.created_at,
               a.name AS assistant_name
          FROM credit_reservations r
          LEFT JOIN assistants a ON a.id = r.assistant_id
         ORDER BY r.created_at DESC
         LIMIT :limit
        """,
        limit=limit,
    )


async def widget_limit(session: AsyncSession, assistant_id: UUID) -> tuple[int | None, int]:
    rows = await run(
        session,
        f"SELECT widget_daily_limit_nanos, {SPENT_TODAY} AS spent FROM assistant_credits "
        "WHERE assistant_id = :assistant_id",
        assistant_id=assistant_id,
    )
    if not rows:  # no credit yet: what it will start with
        return DAILY_LIMIT, 0
    return rows[0].widget_daily_limit_nanos, rows[0].spent


async def set_widget_limit(session: AsyncSession, assistant_id: UUID, nanos: int | None) -> bool:
    rows = await run(
        session,
        "UPDATE assistant_credits SET widget_daily_limit_nanos = :nanos "
        "WHERE assistant_id = :assistant_id RETURNING assistant_id",
        nanos=nanos,
        assistant_id=assistant_id,
    )
    return bool(rows)
