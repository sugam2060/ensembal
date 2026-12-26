"""A throwaway database, migrated from scratch, used through the app's own session code.

Needs the Compose database. Skipped without it, except in CI where that must fail.
"""

import asyncio
import os
import sys
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import URL, make_url, text
from sqlalchemy.ext.asyncio import create_async_engine

from core.config import get_settings
from database.db_engine import dispose_engine

API = Path(__file__).parents[2]
TEST_DATABASE = "support_test"


def fast(url: URL) -> URL:
    """Windows tries ::1 first for "localhost" and waits about 2 s on every connection."""
    return url.set(host="127.0.0.1") if url.host == "localhost" else url


async def recreate_database(superuser_url: str) -> None:
    engine = create_async_engine(superuser_url, isolation_level="AUTOCOMMIT")
    async with engine.connect() as connection:
        await connection.execute(text(f"DROP DATABASE IF EXISTS {TEST_DATABASE} WITH (FORCE)"))
        await connection.execute(text(f"CREATE DATABASE {TEST_DATABASE}"))
    await engine.dispose()


@pytest.fixture(scope="session")
def test_database() -> Iterator[None]:
    settings = get_settings()
    if settings.database_url is None or settings.migration_database_url is None:
        pytest.skip("DATABASE_URL and MIGRATION_DATABASE_URL are not set")
    app_url = fast(make_url(settings.database_url.get_secret_value()))
    admin_url = fast(make_url(settings.migration_database_url.get_secret_value()))

    # .env files from before the worker had a login of its own lack its URL.
    worker_url = (
        fast(make_url(settings.worker_database_url.get_secret_value()))
        if settings.worker_database_url
        else app_url.set(username="worker", password="worker")
    )

    try:
        asyncio.run(recreate_database(admin_url.render_as_string(hide_password=False)))
    except OSError:
        if os.getenv("CI"):
            raise
        pytest.skip("Postgres is not running: docker compose -f infra/docker-compose.yml up -d")

    with pytest.MonkeyPatch.context() as patch:
        for name, url in (
            ("DATABASE_URL", app_url),
            ("WORKER_DATABASE_URL", worker_url),
            ("MIGRATION_DATABASE_URL", admin_url),
        ):
            test_url = url.set(database=TEST_DATABASE)
            patch.setenv(name, test_url.render_as_string(hide_password=False))
        # One connection, so a setting that leaked through the pool would be seen.
        patch.setenv("DB_POOL_SIZE", "1")
        patch.setenv("DB_MAX_OVERFLOW", "0")
        get_settings.cache_clear()
        command.upgrade(Config(API / "alembic.ini"), "head")
        yield
    get_settings.cache_clear()


@pytest.fixture
def anyio_backend() -> tuple[str, dict[str, object]]:
    # As in worker.py: psycopg cannot use Windows' default event loop.
    options: dict[str, object] = {}
    if sys.platform == "win32":
        options["loop_factory"] = asyncio.SelectorEventLoop
    return "asyncio", options


@pytest.fixture
async def database(test_database: None) -> AsyncIterator[None]:
    """A fresh pool per test, because each test has its own event loop."""
    await dispose_engine()
    yield
    await dispose_engine()
