"""Creating a workspace and its first draft version."""

from collections.abc import AsyncIterator

import pytest
from tests.integration.api_helpers import World, running, seed_world

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("database")]


@pytest.fixture
async def world(database: None) -> AsyncIterator[World]:
    async with running(await seed_world()) as ready:
        yield ready


def url(world: World) -> str:
    return f"/v1/tenants/{world.tenant_id}/assistants"


async def test_a_new_workspace_has_a_draft_with_defaults(world: World) -> None:
    status, created = await world.call("owner", "POST", url(world), {"name": "  Billing help  "})

    assert status == 201 and isinstance(created, dict)
    assert created["name"] == "Billing help"
    _, detail = await world.call("owner", "GET", f"{url(world)}/{created['id']}")
    assert detail == created
    assert created["position"] == "right"
    assert created["theme"] == {
        "primary_color": "#5e6ad2",
        "mode": "auto",
        "corners": "round",
        "title": "",
        "suggestions": [],
    }
    assert created["draft"] == {
        "number": 1,
        "instructions": "",
        "model": "claude-sonnet-5-6",
        "tuning": {
            "retrieval_top_k": 20,
            "rerank_top_n": 5,
            "effort": "medium",
            "max_answer_words": 300,
            "chunk_tokens": 400,
            "describe_figures": True,
        },
    }


async def test_chosen_settings_are_saved(world: World) -> None:
    body = {
        "name": "Returns",
        "instructions": "Answer about returns only.",
        "greeting": "Hi there",
        "position": "left",
        "theme": {
            "primary_color": "#112233",
            "mode": "dark",
            "corners": "square",
            "title": "Returns help",
            "suggestions": ["Where is my parcel?"],
        },
        "tuning": {
            "retrieval_top_k": 30,
            "rerank_top_n": 8,
            "effort": "low",
            "max_answer_words": 600,
            "chunk_tokens": 800,
            "describe_figures": False,
        },
    }

    status, created = await world.call("admin", "POST", url(world), body)

    assert status == 201 and isinstance(created, dict) and created["can_edit"] is True
    assert created["greeting"] == "Hi there" and created["position"] == "left"
    assert created["theme"] == body["theme"]
    assert created["draft"]["instructions"] == body["instructions"]
    assert created["draft"]["tuning"] == body["tuning"]


@pytest.mark.parametrize(
    "bad",
    [
        {"name": "   "},
        {"name": "x" * 201},
        {"name": "a\x00b"},
        {"greeting": "x" * 501},
        {"instructions": "x" * 20001},
        {"position": "top"},
        {"temperature": 0.2},
        {"theme": {"primary_color": "red"}},
        {"theme": {"title": "a\u0000b"}},
        {"theme": {"suggestions": ["a\u0000b"]}},
        {"theme": {"primary_color": "#5e6ad2;background:url(//x)"}},
        {"theme": {"css": "body{display:none}"}},
        {"tuning": {"effort": "max"}},
        {"tuning": {"top_p": 0.9}},
        {"tuning": {"retrieval_top_k": 0}},
        {"tuning": {"retrieval_top_k": 5, "rerank_top_n": 6}},
        {"tuning": {"max_answer_words": 100000}},
    ],
)
async def test_bad_input_is_rejected(world: World, bad: dict[str, object]) -> None:
    status, _ = await world.call("owner", "POST", url(world), {"name": "Ok", **bad})

    assert status == 422


async def test_members_do_not_see_a_new_workspace_until_granted(world: World) -> None:
    _, created = await world.call("owner", "POST", url(world), {"name": "Private"})
    assert isinstance(created, dict)

    for who in ("editor", "viewer", "unassigned"):
        assert (await world.call(who, "GET", f"{url(world)}/{created['id']}"))[0] == 404


EDIT = {
    "name": "Renamed",
    "instructions": "Be brief.",
    "model": "claude-haiku-5-5",
    "greeting": "Hello",
    "position": "left",
    "theme": {"primary_color": "#000000"},
    "tuning": {"retrieval_top_k": 10, "rerank_top_n": 3, "max_answer_words": 100},
}


async def test_editing_changes_the_draft_and_keeps_how_documents_are_processed(
    world: World,
) -> None:
    made = {"name": "Returns", "tuning": {"chunk_tokens": 800, "describe_figures": False}}
    _, created = await world.call("owner", "POST", url(world), made)
    assert isinstance(created, dict)
    one = f"{url(world)}/{created['id']}"

    status, edited = await world.call("owner", "PUT", one, EDIT)

    assert status == 200 and isinstance(edited, dict)
    assert (await world.call("owner", "GET", one))[1] == edited
    assert (edited["name"], edited["position"], edited["greeting"]) == ("Renamed", "left", "Hello")
    assert edited["draft"]["number"] == 1 and edited["draft"]["model"] == "claude-haiku-5-5"
    assert edited["draft"]["tuning"] == {
        **EDIT["tuning"],  # type: ignore[dict-item]
        "effort": "medium",
        "chunk_tokens": 800,
        "describe_figures": False,
    }


@pytest.mark.parametrize(
    "bad",
    [
        {"tuning": {**EDIT["tuning"], "chunk_tokens": 500}},  # type: ignore[dict-item]
        {"tuning": {**EDIT["tuning"], "rerank_top_n": 11}},  # type: ignore[dict-item]
        {"model": "no-such-model"},
        {"name": " "},
    ],
)
async def test_an_edit_cannot_set_processing_or_bad_values(
    world: World, bad: dict[str, object]
) -> None:
    _, created = await world.call("owner", "POST", url(world), {"name": "Returns"})
    assert isinstance(created, dict)
    one = f"{url(world)}/{created['id']}"

    status, _ = await world.call("owner", "PUT", one, {**EDIT, **bad})

    assert status == 422
    assert (await world.call("owner", "GET", one))[1] == created
