"""The worker's job queue and database connections, under the worker's own login."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from procrastinate import App, PsycopgConnector
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession

from core.config import get_settings
from database.db_engine import create_engine
from mail import tasks


@asynccontextmanager
async def open_worker() -> AsyncIterator[App]:
    url = get_settings().worker_database_url
    if url is None:
        raise RuntimeError("WORKER_DATABASE_URL is not set")
    engine = create_engine(url.get_secret_value())
    # The queue speaks psycopg; our own queries stay on asyncpg.
    conninfo = make_url(url.get_secret_value()).set(drivername="postgresql")
    app = App(connector=PsycopgConnector(conninfo=conninfo.render_as_string(hide_password=False)))
    tasks.register(app, async_sessionmaker(engine, class_=AsyncSession))
    try:
        async with app.open_async():
            yield app
    finally:
        await engine.dispose()
