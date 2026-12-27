# ruff: noqa: F811  (pytest fixtures are imported, then named as arguments)
"""Publishing: both suites must have been run. What they found is only a warning."""

from typing import Any
from uuid import UUID

import pytest
from langchain_core.messages import AIMessage, BaseMessage
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlmodel import col, select
from tests.integration.api_helpers import World
from tests.integration.test_evals import (  # noqa: F401  (model and world are fixtures)
    Model,
    call,
    case,
    document,
    model,
    run,
    world,
)
from tests.integration.test_retrieval import NEAR, add_document

from catalogue.service import CatalogueService
from core.config import get_settings
from core.errors import InvalidInputError
from database.db_engine import get_session_factory, set_tenant
from database.schema import AssistantVersion, AssistantVersionDocument, EvalRun
from retrieval.service import RetrievalService

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("database")]


@pytest.fixture(autouse=True)
def few_cases(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "eval_min_cases", 1)


def publishing(world: World, rest: str = "") -> str:
    return f"/v1/tenants/{world.tenant_id}/assistants/{world.first}/publishing{rest}"


async def status(world: World) -> Any:
    code, body = await world.call("editor", "GET", publishing(world))
    assert code == 200, body
    return body


async def publish(world: World, expect: int = 200, rest: str = "") -> Any:
    code, body = await world.call("editor", "POST", publishing(world, rest))
    assert code == expect, body
    return body


async def ready(world: World) -> UUID:
    """One document, one question a suite, and both runs passing."""
    made = await document(world)
    for suite in ("rag", "agent"):
        await call(world, "POST", "/cases", case(f"Refunds ({suite})?", suite), expect=201)
        assert (await run(world, suite))["gate_passed"] is True
    return made


def problems(body: Any) -> str:
    return " | ".join(f"{c['suite']}: {p}" for c in body["checks"] for p in c["problems"])


def warnings(body: Any) -> str:
    return " | ".join(f"{c['suite']}: {w}" for c in body["checks"] for w in c["warnings"])


async def test_nothing_is_published_without_both_runs(world: World, model: Model) -> None:
    await document(world)
    before = await status(world)
    assert before["ready"] is False and before["live"] is None
    assert "rag: " in problems(before) and "agent: " in problems(before)

    await call(world, "POST", "/cases", case("Refunds?"), expect=201)
    await run(world, "agent")

    half = await status(world)
    assert half["ready"] is False and "agent: " not in problems(half)
    await publish(world, expect=409)


async def test_publishing_freezes_what_was_tested_and_opens_a_new_draft(
    world: World, model: Model
) -> None:
    await ready(world)
    assert (await status(world))["ready"] is True

    after = await publish(world)

    assert after["live"]["number"] == 1 and after["ready"] is False
    async with get_session_factory()() as session:
        set_tenant(session, world.tenant_id)
        query = select(AssistantVersion).order_by(col(AssistantVersion.number))
        versions = await session.exec(query.where(AssistantVersion.assistant_id == world.first))
        first, draft = versions.all()
        linked = (
            await session.exec(
                select(AssistantVersionDocument).where(
                    AssistantVersionDocument.assistant_version_id == first.id
                )
            )
        ).all()
        assert (first.status, draft.status) == ("frozen", "draft")
        assert (draft.number, draft.instructions, draft.model, draft.retrieval_settings) == (
            2,
            first.instructions,
            first.model,
            first.retrieval_settings,
        )
        assert len(linked) == 1
    await publish(world, expect=409)  # the new draft has not been evaluated


@pytest.mark.parametrize("change", ["instructions", "case", "document"])
async def test_a_change_since_the_run_is_a_warning_not_a_refusal(
    world: World, model: Model, change: str
) -> None:
    await ready(world)
    assert warnings(await status(world)) == ""

    if change == "instructions":
        async with get_session_factory()() as session:
            set_tenant(session, world.tenant_id)
            query = select(AssistantVersion).where(AssistantVersion.assistant_id == world.first)
            draft = (await session.exec(query)).one()
            draft.instructions = "Be brief."
            await session.commit()
    elif change == "case":
        await call(world, "POST", "/cases", case("Another?"), expect=201)
    else:
        await add_document(world.tenant_id, world.first, "new.pdf", ("ready", [("x", NEAR)]))

    body = await status(world)
    assert body["ready"] is True and "changed" in warnings(body)
    await publish(world)


async def test_a_failing_run_is_published_with_a_warning(
    world: World, model: Model, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "eval_min_cases", 20)
    await document(world)
    model.context_is_relevant = False
    model.answer_is_right = False
    await call(world, "POST", "/cases", case("Refunds?", "rag", critical=True), expect=201)
    await call(world, "POST", "/cases", case("Refunds?"), expect=201)
    for suite in ("rag", "agent"):
        assert (await run(world, suite))["gate_passed"] is False

    body = await status(world)

    assert body["ready"] is True and problems(body) == ""
    assert "rag: pass rate 0% is under 90%" in warnings(body)
    assert "rag: 1 must-pass cases failed" in warnings(body)
    assert "needs 20" in warnings(body)
    assert (await publish(world))["live"]["number"] == 1


async def test_a_run_that_did_not_finish_does_not_count(
    world: World, model: Model, monkeypatch: pytest.MonkeyPatch
) -> None:
    await document(world)
    for suite in ("rag", "agent"):
        await call(world, "POST", "/cases", case("Refunds?", suite), expect=201)
    await run(world, "rag")

    async def down(messages: list[BaseMessage]) -> AIMessage:
        raise TimeoutError

    monkeypatch.setattr(model, "ainvoke", down)
    assert (await run(world, "agent"))["status"] == "failed"

    body = await status(world)
    assert body["ready"] is False and "agent: run the evals" in problems(body)
    await publish(world, expect=409)


async def test_the_database_refuses_a_version_without_both_runs(world: World, model: Model) -> None:
    await document(world)
    await call(world, "POST", "/cases", case("Refunds?"), expect=201)
    await run(world, "agent")

    async with get_session_factory()() as session:
        set_tenant(session, world.tenant_id)
        connection = await session.connection()
        with pytest.raises(DBAPIError, match="no finished eval run"):
            await connection.execute(
                text(
                    "UPDATE assistants SET published_version_id = "
                    "(SELECT id FROM assistant_versions WHERE assistant_id = :a) WHERE id = :a"
                ),
                {"a": world.first},
            )


async def test_a_published_version_answers_from_its_own_documents(
    world: World, model: Model
) -> None:
    document_id = await ready(world)
    version = UUID((await publish(world))["live"]["id"])
    await add_document(world.tenant_id, world.first, "new.pdf", ("ready", [("Newer words.", NEAR)]))
    retrieval = RetrievalService(get_session_factory())

    async def titles(version_id: UUID | None) -> set[str]:
        found = await retrieval.search(
            world.tenant_id, world.first, "Refunds", top_k=10, top_n=10, version_id=version_id
        )
        return {p.title for p in found.passages}

    assert await titles(version) == {"guide.pdf"}
    assert await titles(None) == {"guide.pdf", "new.pdf"}

    code, body = await world.call(
        "editor",
        "DELETE",
        f"/v1/tenants/{world.tenant_id}/assistants/{world.first}/documents/{document_id}",
    )
    assert code == 204, body
    assert await titles(version) == set()  # deleted means gone, published or not


async def test_an_earlier_version_can_be_restored_and_the_widget_turned_off(
    world: World, model: Model
) -> None:
    await ready(world)
    first = (await publish(world))["live"]
    for suite in ("rag", "agent"):
        await run(world, suite)
    second = await publish(world)
    assert second["live"]["number"] == 2
    assert [v["number"] for v in second["versions"]] == [2, 1]

    restored = await publish(world, rest=f"/versions/{first['id']}")
    assert restored["live"]["number"] == 1

    code, off = await world.call("editor", "DELETE", publishing(world))
    reply: Any = off
    assert code == 200 and reply["live"] is None
    assert not any(v["is_live"] for v in reply["versions"])
    await publish(world, expect=404, rest=f"/versions/{world.first}")


async def test_a_run_searches_only_the_documents_it_recorded(world: World, model: Model) -> None:
    await ready(world)
    async with get_session_factory()() as session:
        set_tenant(session, world.tenant_id)
        query = select(EvalRun.config).where(col(EvalRun.assistant_id) == world.first)
        config = (await session.exec(query)).first()
        assert config is not None
        recorded = [UUID(v) for v in config["documents"]]
    await add_document(world.tenant_id, world.first, "new.pdf", ("ready", [("Newer words.", NEAR)]))

    found = await RetrievalService(get_session_factory()).search(
        world.tenant_id, world.first, "Refunds", top_k=10, top_n=10, document_versions=recorded
    )

    assert {p.title for p in found.passages} == {"guide.pdf"}


async def test_a_run_from_before_publishing_cannot_be_resumed(
    world: World, model: Model, monkeypatch: pytest.MonkeyPatch
) -> None:
    await ready(world)

    async def down(messages: list[BaseMessage]) -> AIMessage:
        raise TimeoutError

    with monkeypatch.context() as patch:
        patch.setattr(model, "ainvoke", down)
        stopped = await run(world, "agent")
    assert stopped["status"] == "failed"
    await publish(world)

    await call(world, "POST", f"/runs/{stopped['id']}/resume", expect=409)


async def test_turning_off_does_not_drop_the_comparison(world: World, model: Model) -> None:
    await ready(world)
    await publish(world)
    await world.call("editor", "DELETE", publishing(world))

    report = await run(world, "agent")

    async with get_session_factory()() as session:
        set_tenant(session, world.tenant_id)
        again = await session.get(EvalRun, UUID(report["id"]))
        assert again is not None and again.baseline_run_id is not None


async def test_a_retired_model_cannot_go_live(
    world: World, model: Model, monkeypatch: pytest.MonkeyPatch
) -> None:
    await ready(world)

    async def retired(self: CatalogueService, session: object, model_id: str) -> None:
        raise InvalidInputError("this model is no longer offered")

    monkeypatch.setattr(CatalogueService, "require_active", retired)

    await publish(world, expect=422)
