"""Creating an account and joining one by invitation."""

from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.exc import DBAPIError
from sqlmodel import col, delete, update
from tests.integration.api_helpers import World, running, seed_world

from core.config import get_settings
from database.db_engine import get_session_factory, set_tenant
from database.schema import Invitation, Membership
from invitations.service import hash_token

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("database")]


@pytest.fixture
async def world(database: None) -> AsyncIterator[World]:
    async with running(await seed_world()) as ready:
        yield ready


def invitations(world: World) -> str:
    return f"/v1/tenants/{world.tenant_id}/invitations"


async def invite(world: World, who: str = "owner", **extra: object) -> str:
    """Invite the newcomer and return the token from the email."""
    body = {"email": world.users["newcomer"].email, **extra}
    status, _ = await world.call(who, "POST", invitations(world), body)
    assert status == 201
    await world.deliver()
    return world.sent[-1][1].split("/invite/")[1].split()[0]


async def accept(world: World, token: str, who: str = "newcomer") -> int:
    status, _ = await world.call(who, "POST", "/v1/invitations/accept", {"token": token})
    return status


async def test_creating_an_account_makes_the_caller_its_owner(world: World) -> None:
    status, created = await world.call(
        "newcomer", "POST", "/v1/tenants", {"name": "Globex", "website_url": "https://globex.test"}
    )

    assert status == 201 and isinstance(created, dict)
    assert created["role"] == "owner"
    _, mine = await world.call("newcomer", "GET", "/v1/tenants")
    assert isinstance(mine, list)
    assert [(t["name"], t["role"]) for t in mine] == [("Globex", "owner")]
    assert (await world.call("owner", "GET", f"/v1/tenants/{created['id']}"))[0] == 404


async def test_an_invited_user_gets_exactly_the_granted_workspaces(world: World) -> None:
    token = await invite(world, workspaces=[{"assistant_id": str(world.second), "role": "editor"}])

    assert await accept(world, token) == 200

    base = f"/v1/tenants/{world.tenant_id}/assistants"
    _, listed = await world.call("newcomer", "GET", base)
    assert isinstance(listed, list)
    assert [(w["id"], w["can_edit"]) for w in listed] == [(str(world.second), True)]
    assert (await world.call("newcomer", "GET", f"{base}/{world.first}"))[0] == 404


async def test_an_invitation_works_once(world: World) -> None:
    token = await invite(world)

    assert await accept(world, token) == 200
    assert await accept(world, token) == 404


async def test_an_invitation_is_bound_to_its_email(world: World) -> None:
    token = await invite(world)

    assert await accept(world, token, who="stranger") == 403
    assert await accept(world, token) == 200


async def test_a_newer_invitation_replaces_the_older(world: World) -> None:
    old, new = await invite(world), await invite(world)

    assert await accept(world, old) == 404
    assert await accept(world, new) == 200


async def test_a_revoked_or_unknown_invitation_fails(world: World) -> None:
    token = await invite(world)
    _, pending = await world.call("owner", "GET", invitations(world))
    assert isinstance(pending, list)

    await world.call("owner", "DELETE", f"{invitations(world)}/{pending[0]['id']}")

    assert await accept(world, token) == 404
    assert await accept(world, "x" * 43) == 404


async def test_an_expired_invitation_fails(world: World) -> None:
    token = "expired-" + "x" * 40
    async with get_session_factory()() as session:
        set_tenant(session, world.tenant_id)
        session.add(
            Invitation(
                tenant_id=world.tenant_id,
                email=world.users["newcomer"].email,
                account_role="member",
                token_hash=hash_token(token),
                invited_by=world.users["owner"].id,
                expires_at=datetime.now(UTC) - timedelta(minutes=1),
            )
        )
        await session.commit()

    assert await accept(world, token) == 404


async def test_an_invitation_dies_with_the_inviters_access(world: World) -> None:
    token = await invite(world, who="admin")
    admin = f"/v1/tenants/{world.tenant_id}/members/{world.users['admin'].id}"
    await world.call("owner", "DELETE", admin)

    assert await accept(world, token) == 404


async def test_the_database_itself_protects_the_owner(world: World) -> None:
    """Even code that skips the service cannot remove or demote the owner."""
    owner = col(Membership.user_id) == world.users["owner"].id

    for statement in (
        delete(Membership).where(owner),
        update(Membership).where(owner).values(role="admin"),
        update(Membership)
        .where(col(Membership.user_id) == world.users["admin"].id)
        .values(role="owner"),
    ):
        async with get_session_factory()() as session:
            set_tenant(session, world.tenant_id)
            with pytest.raises(DBAPIError, match="the owner cannot"):
                await session.exec(statement)


async def test_an_admin_cannot_replace_the_owners_admin_invitation(world: World) -> None:
    token = await invite(world, account_role="admin")
    body = {"email": world.users["newcomer"].email}

    assert (await world.call("admin", "POST", invitations(world), body))[0] == 403
    assert await accept(world, token) == 200


async def test_removing_a_member_revokes_invitations_waiting_for_them(world: World) -> None:
    viewer, token = world.users["viewer"], "leftover-" + "x" * 40
    async with get_session_factory()() as session:
        set_tenant(session, world.tenant_id)
        session.add(
            Invitation(
                tenant_id=world.tenant_id,
                email=viewer.email,
                account_role="member",
                token_hash=hash_token(token),
                invited_by=world.users["owner"].id,
                expires_at=datetime.now(UTC) + timedelta(days=1),
            )
        )
        await session.commit()
    member = f"/v1/tenants/{world.tenant_id}/members/{viewer.id}"

    assert (await world.call("owner", "DELETE", member))[0] == 204
    assert await accept(world, token, who="viewer") == 404


async def test_one_address_cannot_be_flooded_with_invitations(world: World) -> None:
    body = {"email": world.users["newcomer"].email}
    limit = get_settings().invitations_per_recipient_per_hour

    statuses = [
        (await world.call("owner", "POST", invitations(world), body))[0] for _ in range(limit + 1)
    ]

    assert statuses == [201] * limit + [429]
    await world.deliver()
    assert len(world.sent) == limit


async def test_organization_settings_are_saved(world: World) -> None:
    url = f"/v1/tenants/{world.tenant_id}"
    body = {"name": "  Acme Support  ", "website_url": "https://acme.example.com"}

    status, saved = await world.call("admin", "PUT", url, body)

    assert status == 200 and isinstance(saved, dict)
    assert saved["name"] == "Acme Support"
    assert saved["website_url"] == "https://acme.example.com/"
    assert (await world.call("admin", "GET", url))[1] == saved
    _, cleared = await world.call("owner", "PUT", url, {"name": "Acme", "website_url": None})
    assert isinstance(cleared, dict) and cleared["website_url"] is None


@pytest.mark.parametrize(
    "bad",
    [
        {"name": "  ", "website_url": None},
        {"name": "a\x00b", "website_url": None},
        {"name": "Ok", "website_url": "javascript:alert(1)"},
        {"name": "Ok"},
    ],
)
async def test_bad_organization_settings_are_rejected(world: World, bad: object) -> None:
    status, _ = await world.call("owner", "PUT", f"/v1/tenants/{world.tenant_id}", bad)

    assert status == 422


async def test_a_new_name_reaches_every_membership(world: World) -> None:
    person = world.users["editor"]
    world.users["editor"] = replace(person, name="Edith Renamed")

    status, _ = await world.call("editor", "POST", "/v1/me/sync")

    assert status == 204
    _, members = await world.call("owner", "GET", f"/v1/tenants/{world.tenant_id}/members")
    assert isinstance(members, list)
    names = {m["user_id"]: m["name"] for m in members}
    assert names[person.id] == "Edith Renamed"
    assert names[world.users["viewer"].id] == "viewer"
