"""An account with assistants and credit, granted the way the operator grants it."""

from uuid import UUID, uuid4

from billing.operator import grant
from core.config import get_settings
from database.db_engine import get_session_factory, set_tenant
from database.schema import Assistant, AssistantCredit, CreditAccount, Tenant

CREDIT = 10_000_000  # nano-USD


async def funded_account(credits: int, *names: str) -> tuple[UUID, list[UUID]]:
    tenant_id = uuid4()
    async with get_session_factory()() as session:
        set_tenant(session, tenant_id)
        session.add(Tenant(id=tenant_id, name="Acme"))
        await session.flush()
        assistants = [Assistant(tenant_id=tenant_id, name=name) for name in names]
        session.add_all([*assistants, CreditAccount(tenant_id=tenant_id)])
        await session.commit()
    if credits:
        url = get_settings().migration_database_url
        assert url is not None
        await grant(url.get_secret_value(), tenant_id, credits * CREDIT, "test")
    return tenant_id, [a.id for a in assistants if a.id is not None]


async def money(tenant_id: UUID) -> tuple[int, int, dict[UUID, tuple[int, int]]]:
    """(balance, allocated, {assistant: (balance, held)}) in nano-USD."""
    from sqlmodel import select

    async with get_session_factory()() as session:
        set_tenant(session, tenant_id)
        account = await session.get(CreditAccount, tenant_id)
        assert account is not None
        assert account.balance_nanos is not None and account.allocated_nanos is not None
        wallets = {
            w.assistant_id: (w.balance_nanos or 0, w.held_nanos or 0)
            for w in (await session.exec(select(AssistantCredit))).all()
        }
    return account.balance_nanos, account.allocated_nanos, wallets
