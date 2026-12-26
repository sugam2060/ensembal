"""The worker's job queue: every feature's tasks are registered here.

The queue and waiting emails use the worker's login. Work on an account's data uses
the app's login, so row-level security applies to it as it does to requests.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from procrastinate import App, PsycopgConnector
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


@asynccontextmanager
async def open_worker() -> AsyncIterator[App]:
    url = get_settings().worker_database_url
    if url is None:
        raise RuntimeError("WORKER_DATABASE_URL is not set")
    engine = create_engine(url.get_secret_value())
    # The queue speaks psycopg; our own queries stay on asyncpg.
    conninfo = make_url(url.get_secret_value()).set(drivername="postgresql")
    app = App(connector=PsycopgConnector(conninfo=conninfo.render_as_string(hide_password=False)))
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
