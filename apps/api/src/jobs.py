"""The worker's job queue: every feature's tasks are registered here.

The queue and waiting emails use the worker's login. Work on an account's data uses
the app's login, so row-level security applies to it as it does to requests.
"""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from procrastinate import App, PsycopgConnector
from procrastinate.app import WorkerOptions
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession

from billing import tasks as billing_tasks
from core.config import get_settings
from core.tracing import flush_traces
from database.db_engine import create_engine, get_session_factory
from evals import tasks as eval_tasks
from ingestion import tasks as ingestion_tasks
from llm.metered import drain
from mail import tasks as mail_tasks
from widget import tasks as widget_tasks

logger = logging.getLogger(__name__)

# Inside the API: few jobs at once, to fit a small instance and leave it time for requests.
API_CONCURRENCY = 3
RESTART_SECONDS = 10.0
SHUTDOWN_SECONDS = 20.0  # then running jobs are stopped, to be run again


def queue_conninfo(url: str) -> str:
    """The same database for psycopg: asyncpg calls the TLS setting "ssl", libpq "sslmode"."""
    parsed = make_url(url).set(drivername="postgresql")
    if mode := parsed.query.get("ssl"):
        parsed = parsed.difference_update_query(["ssl"]).update_query_dict({"sslmode": mode})
    return parsed.render_as_string(hide_password=False)


@asynccontextmanager
async def open_worker() -> AsyncIterator[App]:
    url = get_settings().worker_database_url
    if url is None:
        raise RuntimeError("WORKER_DATABASE_URL is not set")
    engine = create_engine(url.get_secret_value())
    # The queue speaks psycopg; our own queries stay on asyncpg.
    app = App(connector=PsycopgConnector(conninfo=queue_conninfo(url.get_secret_value())))
    mail_tasks.register(app, async_sessionmaker(engine, class_=AsyncSession))
    billing_tasks.register(app, get_session_factory())
    ingestion_tasks.register(app, get_session_factory())
    eval_tasks.register(app, get_session_factory())
    widget_tasks.register(app, get_session_factory())
    try:
        async with app.open_async():
            yield app
    finally:
        await drain()
        flush_traces()
        await engine.dispose()


async def work(*, concurrency: int = 5, in_api: bool = False) -> None:
    """Runs the worker until cancelled, then lets its running jobs finish."""
    # Finished jobs are deleted; the outcome lives in email_messages.
    options: WorkerOptions = {"concurrency": concurrency, "delete_jobs": "always"}
    if in_api:
        # The server owns the signals, and stops the worker by cancelling it.
        options["install_signal_handlers"] = False
        options["shutdown_graceful_timeout"] = SHUTDOWN_SECONDS
    async with open_worker() as app:
        await app.run_worker_async(**options)


async def keep_working() -> None:
    """The worker inside the API. A failure must not leave the API running without one."""
    while True:
        try:
            await work(concurrency=API_CONCURRENCY, in_api=True)
        except Exception:
            logger.exception("worker failed, starting it again")
        await asyncio.sleep(RESTART_SECONDS)
