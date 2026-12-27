"""Alembic environment, using the async engine."""

import asyncio
from logging.config import fileConfig
from typing import Any, Literal

from alembic import context
from alembic.autogenerate.api import AutogenContext
from pgvector.sqlalchemy import Vector
from sqlalchemy import Connection, pool, text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlmodel import SQLModel

import database.schema  # noqa: F401  (registers the tables)
from core.config import get_settings

if context.config.config_file_name:
    fileConfig(context.config.config_file_name, disable_existing_loggers=False)

target_metadata = SQLModel.metadata


def database_url() -> str:
    url = get_settings().migration_database_url
    if url is None:
        raise RuntimeError("MIGRATION_DATABASE_URL is not set")
    return url.get_secret_value()


def render_item(type_: str, obj: Any, autogen_context: AutogenContext) -> str | Literal[False]:
    if type_ == "type" and isinstance(obj, Vector):
        autogen_context.imports.add("from pgvector.sqlalchemy import Vector")
        return "Vector()"
    return False


def include_name(name: str | None, type_: str, parent_names: Any) -> bool:
    """The job queue's tables belong to Procrastinate, not to our models."""
    return not (type_ == "table" and name is not None and name.startswith("procrastinate_"))


def run_migrations_offline() -> None:
    """`alembic upgrade head --sql`: print the SQL without connecting."""
    context.configure(
        dialect_name="postgresql", target_metadata=target_metadata, literal_binds=True
    )
    with context.begin_transaction():
        context.run_migrations()


def run_sync_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        render_item=render_item,
        include_name=include_name,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    engine = create_async_engine(database_url(), poolclass=pool.NullPool)
    async with engine.connect() as connection:
        # A hosted owner (Neon) is not a superuser: without this it cannot act as the roles the
        # migrations create, which they do to give them tables and functions. Postgres 16+.
        # A statement, not a connection parameter: Neon drops those.
        await connection.execute(text("SET createrole_self_grant = 'set, inherit'"))
        await connection.commit()  # or Alembic would join this transaction and never commit
        await connection.run_sync(run_sync_migrations)
    await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
