"""An account with one user per role, and a client that can act as any of them."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from uuid import UUID, uuid4

import pytest
from fastapi import Request
from httpx import ASGITransport, AsyncClient

from auth.dependencies import get_current_user
from auth.schemas import CurrentUser
from core.email import Mailer
from database.db_engine import get_session_factory, set_tenant
from database.schema import Assistant, AssistantMember, CreditAccount, Membership, Tenant
from mail import tasks
from mail.app import open_worker
from main import app

ROLES = ("owner", "admin", "editor", "viewer", "unassigned", "stranger")


def user(name: str, suffix: str) -> CurrentUser:
    return CurrentUser(id=f"{name}-{suffix}", email=f"{name}-{suffix}@acme.example.com", name=name)


@dataclass
class World:
    tenant_id: UUID
    first: UUID  # the workspace editor and viewer belong to
    second: UUID  # nobody is assigned to it
    users: dict[str, CurrentUser]
    sent: list[tuple[str, str]] = field(default_factory=list)  # (to, text)
    html: list[str] = field(default_factory=list)
    client: AsyncClient = field(init=False)

    async def call(
        self, who: str, method: str, path: str, body: object | None = None
    ) -> tuple[int, object]:
        response = await self.client.request(method, path, json=body, headers={"x-test-user": who})
        return response.status_code, response.json() if response.content else None

    async def deliver(self, mailer: Mailer | None = None) -> None:
        """Run the worker over the queue once. Without a mailer, capture into `sent`."""
        ours = {person.email for person in self.users.values()}
        sent, pages = self.sent, self.html

        class Outbox(Mailer):
            async def send(self, to: str, subject: str, body: str, html: str | None = None) -> None:
                if to in ours:  # the database is shared with other tests
                    sent.append((to, body))
                    pages.append(html or "")

        with pytest.MonkeyPatch.context() as patch:
            used = mailer or Outbox()
            patch.setattr(tasks, "get_mailer", lambda: used)
            async with open_worker() as worker:
                await worker.run_worker_async(
                    wait=False,
                    delete_jobs="always",
                    listen_notify=False,
                    install_signal_handlers=False,
                )


async def seed_world() -> World:
    suffix = uuid4().hex[:8]
    users = {role: user(role, suffix) for role in (*ROLES, "newcomer")}
    tenant_id = uuid4()
    async with get_session_factory()() as session:
        set_tenant(session, tenant_id)
        session.add(Tenant(id=tenant_id, name="Acme"))
        await session.flush()
        first = Assistant(tenant_id=tenant_id, name="First")
        second = Assistant(tenant_id=tenant_id, name="Second")
        session.add_all([first, second, CreditAccount(tenant_id=tenant_id)])
        for role, account_role in (
            ("owner", "owner"),
            ("admin", "admin"),
            ("editor", "member"),
            ("viewer", "member"),
            ("unassigned", "member"),
        ):
            person = users[role]
            session.add(
                Membership(
                    tenant_id=tenant_id,
                    user_id=person.id,
                    role=account_role,
                    email=person.email,
                    name=person.name,
                )
            )
        await session.flush()
        for role in ("editor", "viewer"):
            session.add(
                AssistantMember(
                    tenant_id=tenant_id, assistant_id=first.id, user_id=users[role].id, role=role
                )
            )
        await session.commit()
    assert first.id is not None and second.id is not None
    return World(tenant_id, first.id, second.id, users)


@asynccontextmanager
async def running(world: World) -> AsyncIterator[World]:
    """Login is faked by a header (JWT checks have their own tests)."""

    def current_user(request: Request) -> CurrentUser:
        return world.users[request.headers["x-test-user"]]

    app.dependency_overrides[get_current_user] = current_user
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            world.client = client
            yield world
    finally:
        app.dependency_overrides.clear()
