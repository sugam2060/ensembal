"""The daily clean-up: conversations are kept for as long as the account says."""

from procrastinate import App

from billing import ledger
from core import rate_limits
from database.db_engine import set_tenant
from widget import repository

QUEUE = "widget"


async def delete_old(sessions: ledger.Sessions, limit: int = 1000) -> None:
    async with sessions() as session:
        tenants = await repository.expired_tenants(session, limit)
        await rate_limits.forget_old(session)
        await session.commit()
    for tenant_id in tenants:
        async with sessions() as session:
            set_tenant(session, tenant_id)
            await repository.delete_expired(session)
            await session.commit()


def register(app: App, sessions: ledger.Sessions) -> None:
    @app.periodic(cron="17 3 * * *")
    @app.task(name="widget:delete_old", queue=QUEUE, queueing_lock="widget:delete_old")
    async def run(timestamp: int) -> None:
        await delete_old(sessions)
