"""One tenant cannot reach another's data, checked against a real Postgres."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text, update
from sqlalchemy.exc import DBAPIError
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from database.db_engine import get_session_factory, set_tenant
from database.schema import (
    Assistant,
    AssistantVersion,
    Chunk,
    Conversation,
    CreditAccount,
    CreditPurchase,
    Document,
    DocumentVersion,
    Membership,
    PublishableKey,
    Tenant,
)

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("database")]


@dataclass
class Seeded:
    tenant_id: UUID
    assistant_id: UUID
    version_id: UUID
    chunk_id: UUID
    user_id: str
    key: str


@asynccontextmanager
async def session_for(tenant_id: UUID | None) -> AsyncIterator[AsyncSession]:
    async with get_session_factory()() as session:
        if tenant_id is not None:
            set_tenant(session, tenant_id)
        yield session


async def seed() -> Seeded:
    """Sign a tenant up exactly as the app would: no bypass, no special function."""
    tenant_id, user_id, key = uuid4(), f"user-{uuid4()}", f"pk_test_{uuid4().hex}"
    async with session_for(tenant_id) as session:
        session.add(Tenant(id=tenant_id, name="Acme"))
        await session.flush()
        assistant = Assistant(tenant_id=tenant_id, name="Help")
        await session.flush()
        document = Document(tenant_id=tenant_id, assistant_id=assistant.id, title="FAQ")
        session.add_all(
            [
                assistant,
                document,
                Membership(
                    tenant_id=tenant_id,
                    user_id=user_id,
                    role="owner",
                    email="owner@acme.test",
                    name="Owner",
                ),
                CreditAccount(tenant_id=tenant_id),
            ]
        )
        await session.flush()
        version = AssistantVersion(
            tenant_id=tenant_id,
            assistant_id=assistant.id,
            number=1,
            instructions="Be helpful",
            model="claude-sonnet-5-6",
            retrieval_settings={},
        )
        document_version = DocumentVersion(
            tenant_id=tenant_id,
            assistant_id=assistant.id,
            document_id=document.id,
            number=1,
            storage_key="faq.md",
            media_type="text/markdown",
            size_bytes=10,
            content_sha256=b"x",
        )
        session.add_all(
            [
                version,
                document_version,
                PublishableKey(tenant_id=tenant_id, assistant_id=assistant.id, key=key),
            ]
        )
        await session.flush()
        chunk = Chunk(
            tenant_id=tenant_id,
            document_version_id=document_version.id,
            ordinal=0,
            content="Refunds take five days",
            token_count=4,
            embedding=[0.1, 0.2, 0.3],
            embedding_model="test",
            kind="text",
            content_hash=b"hash",
        )
        session.add(chunk)
        await session.commit()
    return Seeded(tenant_id, assistant.id, version.id, chunk.id, user_id, key)


async def test_every_table_with_tenant_id_has_forced_rls_and_a_policy() -> None:
    query = text("""
        SELECT c.relname FROM pg_class c
          JOIN pg_attribute a ON a.attrelid = c.oid AND a.attname = 'tenant_id'
         WHERE c.relkind = 'r' AND c.relnamespace = 'public'::regnamespace
           AND NOT (c.relrowsecurity AND c.relforcerowsecurity AND EXISTS (
               SELECT 1 FROM pg_policies p
                WHERE p.tablename = c.relname AND p.policyname = 'tenant_isolation'))
    """)
    async with session_for(None) as session:
        unprotected = (await session.connection()).execute(query)
        assert (await unprotected).scalars().all() == []


async def test_app_login_cannot_bypass_rls() -> None:
    query = text("""
        SELECT rolsuper OR rolbypassrls
               OR EXISTS (SELECT 1 FROM pg_tables
                           WHERE schemaname = 'public'
                             AND pg_has_role(current_user, tableowner, 'MEMBER'))
          FROM pg_roles WHERE rolname = current_user
    """)
    async with session_for(None) as session:
        connection = await session.connection()
        assert (await connection.execute(query)).scalar_one() is False


async def test_a_tenant_reads_only_its_own_rows() -> None:
    a, b = await seed(), await seed()

    async with session_for(a.tenant_id) as session:
        assert [t.id for t in await session.exec(select(Tenant))] == [a.tenant_id]
        assert [x.id for x in await session.exec(select(Assistant))] == [a.assistant_id]
        assert await session.get(Assistant, b.assistant_id) is None


async def test_vector_search_returns_only_the_tenants_chunks() -> None:
    a, _ = await seed(), await seed()
    # pgvector adds l2_distance at runtime; the type stubs do not know it.
    distance = col(Chunk.embedding).l2_distance([0.1, 0.2, 0.3])  # type: ignore[attr-defined]
    nearest = select(Chunk.id).order_by(distance).limit(10)

    async with session_for(a.tenant_id) as session:
        assert list(await session.exec(nearest)) == [a.chunk_id]


async def test_without_a_tenant_nothing_is_visible_even_on_a_reused_connection() -> None:
    a = await seed()  # leaves its connection in the pool of one

    async with session_for(None) as session:
        assert list(await session.exec(select(Assistant))) == []
        assert await session.get(Tenant, a.tenant_id) is None


async def test_a_tenant_cannot_write_into_another() -> None:
    a, b = await seed(), await seed()

    async with session_for(a.tenant_id) as session:
        session.add(Document(tenant_id=b.tenant_id, assistant_id=b.assistant_id, title="planted"))
        with pytest.raises(DBAPIError, match="row-level security"):
            await session.commit()

    async with session_for(a.tenant_id) as session:
        rename = update(Assistant).where(col(Assistant.id) == b.assistant_id).values(name="taken")
        await session.exec(rename)
        await session.commit()

    async with session_for(b.tenant_id) as session:
        untouched = await session.get(Assistant, b.assistant_id)
        assert untouched is not None and untouched.name == "Help"


async def test_a_row_cannot_link_to_another_tenants_parent() -> None:
    a, b = await seed(), await seed()

    async with session_for(a.tenant_id) as session:
        session.add(
            Conversation(tenant_id=a.tenant_id, assistant_id=b.assistant_id, source="widget")
        )
        with pytest.raises(DBAPIError, match="foreign key"):
            await session.commit()


async def test_cross_tenant_functions_find_without_a_tenant() -> None:
    a = await seed()

    async with session_for(None) as session:
        connection = await session.connection()
        resolved = await connection.execute(
            text("SELECT * FROM resolve_publishable_key(:key)"), {"key": a.key}
        )
        assert resolved.one() == (a.tenant_id, a.assistant_id)
        memberships = await connection.execute(
            text("SELECT * FROM memberships_for_user(:user)"), {"user": a.user_id}
        )
        assert memberships.one() == (a.tenant_id, "Acme", "owner")


@pytest.mark.parametrize(
    "call",
    ["stale_reservations(10)", "tenants_with_expired_conversations(10)"],
)
async def test_scheduled_job_functions_run_as_the_app(call: str) -> None:
    async with session_for(None) as session:
        connection = await session.connection()
        await connection.execute(text(f"SELECT * FROM {call}"))


async def test_the_app_cannot_call_the_operator_function_or_grant_credits() -> None:
    a = await seed()

    async with session_for(None) as session:
        connection = await session.connection()
        with pytest.raises(DBAPIError, match="permission denied"):
            await connection.execute(text("SELECT * FROM operator_usage(now(), now())"))

    async with session_for(a.tenant_id) as session:
        session.add(CreditPurchase(tenant_id=a.tenant_id, amount_nanos=1, note="free money"))
        with pytest.raises(DBAPIError, match="permission denied"):
            await session.commit()


async def test_a_version_without_a_finished_eval_cannot_be_published() -> None:
    a = await seed()

    async with session_for(a.tenant_id) as session:
        publish = update(Assistant).where(col(Assistant.id) == a.assistant_id)
        with pytest.raises(DBAPIError, match="no finished eval run"):
            await session.exec(publish.values(published_version_id=a.version_id))


async def test_a_frozen_version_cannot_change() -> None:
    a = await seed()
    this_version = update(AssistantVersion).where(col(AssistantVersion.id) == a.version_id)

    async with session_for(a.tenant_id) as session:
        await session.exec(this_version.values(status="frozen", frozen_at=text("now()")))
        await session.commit()
        with pytest.raises(DBAPIError, match="is frozen"):
            await session.exec(this_version.values(instructions="changed"))


async def test_definer_functions_search_temporary_tables_last() -> None:
    query = text("""
        SELECT proname FROM pg_proc
         WHERE prosecdef AND pronamespace = 'public'::regnamespace
           AND NOT coalesce(array_to_string(proconfig, ';') LIKE '%pg_temp', false)
    """)
    async with session_for(None) as session:
        connection = await session.connection()
        assert (await connection.execute(query)).scalars().all() == []
