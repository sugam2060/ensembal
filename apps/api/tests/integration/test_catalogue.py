"""The model catalogue: shared by every account, written only by migrations."""

from collections.abc import AsyncIterator

import pytest
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError
from tests.integration.api_helpers import World, running, seed_world

from database.db_engine import get_session_factory

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("database")]


@pytest.fixture
async def world(database: None) -> AsyncIterator[World]:
    async with running(await seed_world()) as ready:
        yield ready


def url(world: World) -> str:
    return f"/v1/tenants/{world.tenant_id}/assistants"


async def test_anyone_signed_in_reads_the_same_catalogue(world: World) -> None:
    status, models = await world.call("owner", "GET", "/v1/models")
    _, seen_by_outsider = await world.call("stranger", "GET", "/v1/models")

    assert status == 200 and isinstance(models, list)
    assert seen_by_outsider == models
    assert [(m["provider"], m["model_id"]) for m in models] == [
        ("anthropic", "claude-haiku-5-5"),
        ("anthropic", "claude-sonnet-5-6"),
        ("anthropic", "claude-opus-5-6"),
        ("anthropic", "claude-fable-5-2"),
        ("openai", "gpt-6-luna"),
        ("openai", "gpt-6.1-terra"),
        ("openai", "gpt-6.2-sol"),
        ("openai", "gpt-6.3-astra"),
    ]
    haiku = models[0]
    assert haiku["input_nanos_per_token"] == 100 and haiku["output_nanos_per_token"] == 500
    assert haiku["long_context"] == {
        "over_tokens": 100_000,
        "input_nanos_per_token": 500,
        "output_nanos_per_token": 2500,
    }
    assert models[1]["long_context"] is None


async def test_the_chosen_model_is_saved_on_the_draft(world: World) -> None:
    body = {"name": "Returns", "model": "gpt-6.2-sol"}

    status, created = await world.call("owner", "POST", url(world), body)

    assert status == 201 and isinstance(created, dict)
    assert created["draft"]["model"] == "gpt-6.2-sol"


async def test_a_model_outside_the_catalogue_is_refused(world: World) -> None:
    body = {"name": "Returns", "model": "gpt-2"}

    status, _ = await world.call("owner", "POST", url(world), body)

    assert status == 422


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE ai_models SET input_nanos_per_token = 0",
        "DELETE FROM ai_models",
        "INSERT INTO ai_models (model_id, provider, display_name, input_nanos_per_token,"
        " output_nanos_per_token) VALUES ('x', 'openai', 'x', 1, 1)",
    ],
)
async def test_the_app_cannot_change_prices(statement: str) -> None:
    async with get_session_factory()() as session:
        with pytest.raises(ProgrammingError, match="permission denied"):
            await session.exec(text(statement))  # type: ignore[call-overload]
