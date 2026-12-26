"""The tenant must be applied again in every transaction, because the setting is local."""

from collections.abc import Iterator
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.ext.asyncio import AsyncEngine
from sqlalchemy.pool import AsyncAdaptedQueuePool

from core.config import get_settings
from database.db_engine import TENANT_KEY, TenantSession, get_engine


def test_every_transaction_sets_the_tenant() -> None:
    applied: list[str] = []
    engine = create_engine("sqlite://")

    def set_config(name: str, value: str, is_local: bool) -> str:
        applied.append(value)
        return value

    @event.listens_for(engine, "connect")
    def register(connection: Any, record: Any) -> None:
        connection.create_function("set_config", 3, set_config)

    tenant_id = uuid4()
    with TenantSession(engine) as session:
        session.info[TENANT_KEY] = tenant_id
        for _ in range(2):
            session.connection().execute(text("SELECT 1"))
            session.commit()

    assert applied == [str(tenant_id)] * 2


@pytest.fixture
def pool_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    # Environment variables win over .env. No connection is opened.
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost:5432/db")
    monkeypatch.setenv("DB_POOL_SIZE", "3")
    monkeypatch.setenv("DB_MAX_OVERFLOW", "2")
    monkeypatch.setenv("DB_POOL_TIMEOUT", "7")
    monkeypatch.setenv("DB_POOL_RECYCLE", "600")
    get_settings.cache_clear()
    get_engine.cache_clear()
    yield
    get_settings.cache_clear()
    get_engine.cache_clear()


def test_engine_is_async_and_pooled_from_the_environment(pool_env: None) -> None:
    engine = get_engine()

    assert isinstance(engine, AsyncEngine)
    assert engine.dialect.is_async
    pool = engine.pool
    assert isinstance(pool, AsyncAdaptedQueuePool)
    assert pool.size() == 3
    assert pool.timeout() == 7
    # SQLAlchemy has no public accessor for these two.
    assert pool._max_overflow == 2
    assert pool._recycle == 600
