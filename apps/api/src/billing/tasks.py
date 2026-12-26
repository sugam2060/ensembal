"""What the worker does about credit."""

from procrastinate import App

from billing import ledger

QUEUE = "billing"


def register(app: App, sessions: ledger.Sessions) -> None:
    @app.periodic(cron="*/5 * * * *")
    @app.task(name="billing:expire_holds", queue=QUEUE, queueing_lock="billing:expire_holds")
    async def expire_holds(timestamp: int) -> None:
        await ledger.expire_stale(sessions)
