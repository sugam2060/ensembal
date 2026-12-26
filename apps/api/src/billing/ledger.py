"""Hold before a paid call, settle after it. Each is its own short transaction.

The caller holds no transaction while the model runs, so both take a session factory.
"""

import logging
from dataclasses import asdict, dataclass
from uuid import UUID, uuid4

from sqlalchemy import func
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel import col, select, update
from sqlmodel.ext.asyncio.session import AsyncSession

from billing import repository
from billing.money import Price, Usage, charge
from core.errors import InsufficientCreditError
from database.db_engine import set_tenant
from database.schema import CreditReservation

logger = logging.getLogger(__name__)

Sessions = async_sessionmaker[AsyncSession]


@dataclass(frozen=True)
class Payer:
    """The assistant whose credit pays."""

    tenant_id: UUID
    assistant_id: UUID


async def hold(
    sessions: Sessions,
    payer: Payer,
    *,
    purpose: str,
    model: str,
    price: Price,
    markup_percent: int,
    amount: int,
    from_widget: bool = False,
) -> UUID:
    """Set the worst-case cost aside, or refuse."""
    reservation_id = uuid4()
    async with sessions() as session:
        set_tenant(session, payer.tenant_id)
        held = await repository.take_hold(
            session, payer.tenant_id, payer.assistant_id, amount, from_widget=from_widget
        )
        if not held:
            raise InsufficientCreditError("this assistant does not have enough credit")
        session.add(
            CreditReservation(
                id=reservation_id,
                tenant_id=payer.tenant_id,
                assistant_id=payer.assistant_id,
                purpose=purpose,
                from_widget=from_widget,
                model=model,
                held_nanos=amount,
                price={**asdict(price), "markup_percent": markup_percent},
            )
        )
        await session.commit()
    return reservation_id


async def settle(
    sessions: Sessions, tenant_id: UUID, reservation_id: UUID, usage: Usage | None
) -> int | None:
    """Charge what was used, at the rates held. No usage releases the hold for free.

    Returns the cost, or None if the hold was already closed.
    """
    return await _close(sessions, tenant_id, reservation_id, usage, status="settled")


async def expire_stale(sessions: Sessions, limit: int = 100) -> int:
    """A hold this old means a crash. Charge it in full, so we never undercharge."""
    async with sessions() as session:
        stale = await repository.stale_holds(session, limit)
    for row in stale:
        await _close(sessions, row.tenant_id, row.reservation_id, None, status="expired")
    return len(stale)


async def _close(
    sessions: Sessions,
    tenant_id: UUID,
    reservation_id: UUID,
    usage: Usage | None,
    *,
    status: str,
) -> int | None:
    async with sessions() as session:
        set_tenant(session, tenant_id)
        query = (
            select(CreditReservation).where(col(CreditReservation.id) == reservation_id)
        ).with_for_update()
        row = (await session.exec(query)).one_or_none()
        if row is None or row.status != "held" or row.assistant_id is None:
            return None  # already settled
        cost = row.held_nanos if status == "expired" else 0
        if usage is not None and row.price is not None:
            rates = dict(row.price)
            markup = rates.pop("markup_percent")
            cost = charge(Price(**rates), usage, markup)
        if cost > row.held_nanos:
            logger.warning("reservation %s cost more than its hold", reservation_id)
        await session.exec(
            update(CreditReservation)
            .where(col(CreditReservation.id) == reservation_id)
            .values(
                status=status,
                actual_nanos=cost,
                input_tokens=usage.input if usage else None,
                output_tokens=usage.output if usage else None,
                cached_input_tokens=usage.cached if usage else None,
                cache_write_tokens=usage.cache_write if usage else None,
                settled_at=func.now(),
            )
        )
        await repository.charge_wallets(
            session,
            tenant_id,
            row.assistant_id,
            held=row.held_nanos,
            cost=cost,
            from_widget=row.from_widget,
            held_at=row.created_at,  # type: ignore[arg-type]
        )
        await session.commit()
    return cost
