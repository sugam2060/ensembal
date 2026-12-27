"""Every /v1 route against every role."""

from collections.abc import AsyncIterator
from uuid import uuid4

import pytest
from tests.integration.api_helpers import ROLES, World, running, seed_world

from main import app

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("database")]

T = "/v1/tenants/{tenant_id}"
W = T + "/assistants/{assistant_id}"
NEW_INVITE = {"email": f"someone-{uuid4().hex}@acme.example.com"}
GRANT = {"role": "viewer"}
NEW_WORKSPACE = {"name": "Billing help"}
TRANSFER = {"amount_nanos": -1}  # takes back from an empty wallet
ORGANIZATION = {"name": "Acme Support", "website_url": "https://acme.example.com"}

UPDATE = {
    "name": "Renamed",
    "instructions": "Be brief.",
    "model": "claude-sonnet-5-6",
    "greeting": "Hello",
    "position": "left",
    "theme": {"primary_color": "#000000"},
    "tuning": {"retrieval_top_k": 10, "rerank_top_n": 3, "max_answer_words": 100},
}

# Expected status, in the order of ROLES:    owner admin editor viewer unassigned stranger
MATRIX: list[tuple[str, str, object, tuple[int, ...]]] = [
    ("GET", T, None, (200, 200, 200, 200, 200, 404)),
    ("GET", T + "/assistants", None, (200, 200, 200, 200, 200, 404)),
    ("GET", W, None, (200, 200, 200, 200, 404, 404)),
    # These assistants have no draft, so an allowed caller is told so.
    ("PUT", W, UPDATE, (409, 409, 409, 403, 404, 404)),
    # Nothing is uploaded, so an allowed search finds nothing and pays nothing.
    ("POST", W + "/search", {"question": "returns?"}, (200, 200, 200, 403, 404, 404)),
    ("POST", W + "/chat", {"question": "returns?"}, (409, 409, 409, 403, 404, 404)),
    # the seeded assistants have no draft, so there is nothing to publish yet
    ("GET", W + "/widget", None, (200, 200, 200, 200, 404, 404)),
    ("PUT", W + "/widget/origins", {"origins": []}, (200, 200, 200, 403, 404, 404)),
    # no credit has been given to this assistant yet
    ("PUT", W + "/widget/limit", {"credits": 1}, (409, 409, 403, 403, 403, 404)),
    ("POST", W + "/widget/key", None, (200, 200, 200, 403, 404, 404)),
    ("DELETE", W + "/widget/key", None, (200, 200, 200, 403, 404, 404)),
    ("GET", W + "/widget/tickets", None, (200, 200, 200, 403, 404, 404)),
    (
        "PUT",
        W + "/widget/tickets/{ticket_id}",
        {"status": "closed"},
        (404, 404, 404, 403, 404, 404),
    ),
    ("GET", W + "/publishing", None, (409, 409, 409, 409, 404, 404)),
    ("POST", W + "/publishing", None, (409, 409, 409, 403, 404, 404)),
    ("POST", W + "/publishing/versions/{version_id}", None, (404, 404, 404, 403, 404, 404)),
    ("DELETE", W + "/publishing", None, (409, 409, 409, 403, 404, 404)),
    ("GET", W + "/evals/cases?suite=rag", None, (200, 200, 200, 200, 404, 404)),
    (
        "POST",
        W + "/evals/cases",
        {"suite": "rag", "question": "q", "reference_answer": "a"},
        (201, 201, 201, 403, 404, 404),
    ),
    (
        "POST",
        W + "/evals/cases/approve",
        {"case_ids": [str(uuid4())]},
        (404, 404, 404, 403, 404, 404),
    ),
    (
        "POST",
        W + "/evals/cases/generate",
        {"suite": "rag", "count": 1},
        (409, 409, 409, 403, 404, 404),
    ),
    (
        "POST",
        W + "/evals/cases/improve",
        {"suite": "rag", "question": "q", "reference_answer": "a"},
        (409, 409, 409, 403, 404, 404),
    ),
    (
        "PUT",
        W + "/evals/cases/{case_id}",
        {"suite": "rag", "question": "q", "reference_answer": "a"},
        (404, 404, 404, 403, 404, 404),
    ),
    ("DELETE", W + "/evals/cases/{case_id}", None, (404, 404, 404, 403, 404, 404)),
    ("GET", W + "/evals/estimate?suite=rag", None, (409, 409, 409, 409, 404, 404)),
    ("GET", W + "/evals/agreement?suite=rag", None, (200, 200, 200, 200, 404, 404)),
    ("GET", W + "/evals/runs?suite=rag", None, (200, 200, 200, 200, 404, 404)),
    ("POST", W + "/evals/runs", {"suite": "rag"}, (409, 409, 409, 403, 404, 404)),
    ("GET", W + "/evals/runs/{run_id}", None, (404, 404, 404, 404, 404, 404)),
    ("POST", W + "/evals/runs/{run_id}/resume", None, (404, 404, 404, 403, 404, 404)),
    (
        "PUT",
        W + "/evals/runs/{run_id}/results/{case_id}",
        {"agrees": True},
        (404, 404, 404, 403, 404, 404),
    ),
    (
        "POST",
        W + "/evals/runs/{run_id}/cases/{case_id}/rerun",
        None,
        (404, 404, 404, 403, 404, 404),
    ),
    ("POST", W + "/evals/runs/{run_id}/advice", None, (404, 404, 404, 403, 404, 404)),
    (
        "POST",
        W + "/evals/runs/{run_id}/advice/apply",
        {"instructions": "", "tuning": {}},
        (404, 404, 404, 403, 404, 404),
    ),
    ("GET", W + "/documents", None, (200, 200, 200, 200, 404, 404)),
    # No body: an allowed caller gets past the permission check to "no file".
    ("POST", W + "/documents", None, (422, 422, 422, 403, 404, 404)),
    ("POST", W + "/documents/{document_id}/versions", None, (422, 422, 422, 403, 404, 404)),
    ("DELETE", W + "/documents/{document_id}", None, (404, 404, 404, 403, 404, 404)),
    ("GET", W + "/documents/{document_id}/chunks", None, (404, 404, 404, 404, 404, 404)),
    ("PUT", T, ORGANIZATION, (200, 200, 403, 403, 403, 404)),
    ("POST", "/v1/me/sync", None, (204, 204, 204, 204, 204, 204)),
    ("POST", T + "/assistants", NEW_WORKSPACE, (201, 201, 403, 403, 403, 404)),
    ("GET", T + "/credits", None, (200, 200, 403, 403, 403, 404)),
    ("POST", W + "/credit-transfers", TRANSFER, (409, 409, 403, 403, 403, 404)),
    ("GET", T + "/members", None, (200, 200, 403, 403, 403, 404)),
    ("PATCH", T + "/members/{user_id}", {"role": "admin"}, (200, 403, 403, 403, 403, 404)),
    ("DELETE", T + "/members/{user_id}", None, (204, 204, 403, 403, 403, 404)),
    ("GET", W + "/members", None, (200, 200, 403, 403, 404, 404)),
    ("PUT", W + "/members/{user_id}", GRANT, (204, 204, 403, 403, 404, 404)),
    ("DELETE", W + "/members/{user_id}", None, (204, 204, 403, 403, 404, 404)),
    ("POST", T + "/invitations", NEW_INVITE, (201, 201, 403, 403, 403, 404)),
    ("GET", T + "/invitations", None, (200, 200, 403, 403, 403, 404)),
    ("DELETE", T + "/invitations/{invitation_id}", None, (204, 204, 403, 403, 403, 404)),
    ("POST", T + "/invitations/{invitation_id}/resend", None, (201, 201, 403, 403, 403, 404)),
]
# Routes any signed-in user may call; they are covered in test_accounts.py.
NOT_ACCOUNT_SCOPED = {
    ("POST", "/v1/tenants"),
    ("GET", "/v1/tenants"),
    ("POST", "/v1/invitations/accept"),
    ("GET", "/v1/models"),  # covered in test_catalogue.py
}
# A website's visitors, not signed in: a session token guards them (test_widget.py).
PUBLIC = {
    ("GET", "/v1/widget/{key}/appearance"),
    ("POST", "/v1/widget/{key}/sessions"),
    ("OPTIONS", "/v1/widget/{key}/sessions"),
    ("POST", "/v1/widget/{key}/chat"),
    ("GET", "/v1/widget/{key}/conversation"),
    ("POST", "/v1/widget/{key}/tickets"),
}


@pytest.fixture
async def world(database: None) -> AsyncIterator[World]:
    async with running(await seed_world()) as ready:
        yield ready


async def fill(world: World, path: str) -> str:
    invitation_id = ""
    if "{invitation_id}" in path:
        status, body = await world.call(
            "owner",
            "POST",
            T.format(tenant_id=world.tenant_id) + "/invitations",
            {"email": f"pending-{uuid4().hex}@acme.example.com"},
        )
        assert status == 201 and isinstance(body, dict)
        invitation_id = body["id"]
    # The target of member routes: the viewer of the first workspace.
    return path.format(
        tenant_id=world.tenant_id,
        assistant_id=world.first,
        user_id=world.users["viewer"].id,
        invitation_id=invitation_id,
        document_id=uuid4(),
        case_id=uuid4(),
        run_id=uuid4(),
        version_id=uuid4(),
        ticket_id=uuid4(),
    )


@pytest.mark.parametrize("who", ROLES)
@pytest.mark.parametrize(("method", "path", "body", "expected"), MATRIX)
async def test_route_permissions(
    world: World, method: str, path: str, body: object, expected: tuple[int, ...], who: str
) -> None:
    url = await fill(world, path)
    if who == "viewer" and method in ("PATCH", "DELETE") and "{user_id}" in path:
        url = url.replace(world.users["viewer"].id, world.users["editor"].id)

    status, _ = await world.call(who, method, url, body)

    assert status == expected[ROLES.index(who)]


async def test_the_matrix_covers_every_v1_route() -> None:
    listed = {(method, path.split("?")[0]) for method, path, _, _ in MATRIX} | NOT_ACCOUNT_SCOPED
    served = {
        (method.upper(), path)
        for path, operations in app.openapi()["paths"].items()
        if path.startswith("/v1")
        for method in operations
    }

    assert served == listed | PUBLIC


async def test_workspace_members_cannot_reach_the_other_workspace(world: World) -> None:
    base = T.format(tenant_id=world.tenant_id) + "/assistants"

    for who in ("editor", "viewer"):
        assert (await world.call(who, "GET", f"{base}/{world.second}"))[0] == 404
        _, listed = await world.call(who, "GET", base)
        assert isinstance(listed, list)
        assert [w["id"] for w in listed] == [str(world.first)]
        assert listed[0]["can_edit"] is (who == "editor")


async def test_removing_a_member_ends_access_at_once(world: World) -> None:
    member = f"{T.format(tenant_id=world.tenant_id)}/members/{world.users['editor'].id}"

    assert (await world.call("owner", "DELETE", member))[0] == 204
    assert (await world.call("editor", "GET", T.format(tenant_id=world.tenant_id)))[0] == 404


async def test_nobody_can_remove_or_change_the_owner(world: World) -> None:
    owner = f"{T.format(tenant_id=world.tenant_id)}/members/{world.users['owner'].id}"

    for who in ("owner", "admin"):
        assert (await world.call(who, "DELETE", owner))[0] == 403
    assert (await world.call("owner", "PATCH", owner, {"role": "member"}))[0] == 403


async def test_only_the_owner_manages_admins(world: World) -> None:
    base = T.format(tenant_id=world.tenant_id)
    invite = {"email": f"boss-{uuid4().hex}@acme.example.com", "account_role": "admin"}

    assert (await world.call("admin", "POST", base + "/invitations", invite))[0] == 403
    admin = f"{base}/members/{world.users['admin'].id}"
    assert (await world.call("admin", "DELETE", admin))[0] == 403
    assert (await world.call("owner", "DELETE", admin))[0] == 204


async def test_a_demoted_admin_does_not_get_old_workspaces_back(world: World) -> None:
    member = f"{T.format(tenant_id=world.tenant_id)}/members/{world.users['editor'].id}"
    workspaces = T.format(tenant_id=world.tenant_id) + "/assistants"

    await world.call("owner", "PATCH", member, {"role": "admin"})
    await world.call("owner", "PATCH", member, {"role": "member"})

    assert (await world.call("editor", "GET", workspaces))[1] == []
