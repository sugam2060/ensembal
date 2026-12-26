"""Async engine, session factory and tenant scoping."""

from collections.abc import AsyncIterator
from functools import lru_cache
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, event, text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlalchemy.orm import SessionTransaction
from sqlmodel import Session
from sqlmodel.ext.asyncio.session import AsyncSession

from core.config import get_settings

TENANT_KEY = "tenant_id"


class TenantSession(Session):
    """Sets app.tenant_id at the start of every transaction, so RLS always has it."""


@event.listens_for(TenantSession, "after_begin")
def _apply_tenant(session: Any, transaction: SessionTransaction, connection: Connection) -> None:
    tenant_id = session.info.get(TENANT_KEY)
    if tenant_id is not None:
        # The third argument makes the setting local to this transaction, so a
        # pooled connection never carries one tenant's id into the next request.
        connection.execute(
            text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
            {"tenant_id": str(tenant_id)},
        )


def set_tenant(session: AsyncSession, tenant_id: UUID) -> None:
    """Scope a session to one tenant. Call before its first query."""
    if session.in_transaction():
        raise RuntimeError("set_tenant must be called before the transaction starts")
    session.info[TENANT_KEY] = tenant_id


def create_engine(url: str) -> AsyncEngine:
    """An async engine whose pool is AsyncAdaptedQueuePool.

    A returned connection is rolled back, which also discards app.tenant_id.
    """
    settings = get_settings()
    return create_async_engine(
        url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout,
        pool_recycle=settings.db_pool_recycle,
        pool_pre_ping=settings.db_pool_pre_ping,
        hide_parameters=True,  # no emails, hashes or message content in error logs
    )


@lru_cache
def get_engine() -> AsyncEngine:
    """The one engine of the API process. The worker has its own login and engine."""
    url = get_settings().database_url
    if url is None:
        raise RuntimeError("DATABASE_URL is not set")
    return create_engine(url.get_secret_value())


@lru_cache
def get_session_factory() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(
        get_engine(),
        class_=AsyncSession,
        sync_session_class=TenantSession,
        expire_on_commit=False,
    )


async def get_session() -> AsyncIterator[AsyncSession]:
    """One session per request. Services commit; anything uncommitted is rolled back."""
    async with get_session_factory()() as session:
        yield session


async def dispose_engine() -> None:
    if get_engine.cache_info().currsize:
        await get_engine().dispose()
    get_session_factory.cache_clear()
    get_engine.cache_clear()
