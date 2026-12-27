# ruff: noqa: F811  (pytest fixtures are imported, then named as arguments)
"""The visitor's side: sessions, chat, memory, limits and the contact form."""

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import Response
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage
from sqlalchemy import text
from sqlmodel import col, select
from tests.integration.api_helpers import World
from tests.integration.test_evals import Model, message, model, world  # noqa: F401
from tests.integration.test_publishing import publish, ready

from core import rate_limits
from core.config import get_settings
from core.errors import TooManyRequestsError
from database.db_engine import get_session_factory, set_tenant
from database.schema import Conversation, CreditReservation, Message, Ticket
from widget import stream, tasks
from widget.service import WidgetService

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("database")]

SITE = "https://shop.example.com"


@pytest.fixture(autouse=True)
def easy_gate(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "eval_min_cases", 1)


@pytest.fixture(autouse=True)
def streaming(monkeypatch: pytest.MonkeyPatch) -> list[list[BaseMessage]]:
    """The stand-in model also streams, and remembers what it was sent."""
    seen: list[list[BaseMessage]] = []

    async def astream(self: Model, messages: list[BaseMessage]) -> AsyncIterator[AIMessageChunk]:
        seen.append(messages)
        reply: AIMessage = await self.ainvoke(messages)
        calls = [
            {"name": c["name"], "args": json.dumps(c["args"]), "id": c["id"], "index": i}
            for i, c in enumerate(reply.tool_calls)
        ]
        words = str(reply.content).split(" ")
        for i, word in enumerate(words):
            last = i == len(words) - 1
            yield AIMessageChunk(
                content=word if last else word + " ",
                tool_call_chunks=calls if last else [],
                usage_metadata=reply.usage_metadata if last else None,
            )

    real = Model.ainvoke

    async def ainvoke(self: Model, messages: list[BaseMessage]) -> AIMessage:
        asked = str(messages[0].content)
        if asked.startswith("Summarize"):
            return message("They asked about refunds.")
        return await real(self, messages)

    monkeypatch.setattr(Model, "ainvoke", ainvoke)
    monkeypatch.setattr(Model, "astream", astream, raising=False)
    return seen


def manage(world: World, rest: str = "") -> str:
    return f"/v1/tenants/{world.tenant_id}/assistants/{world.first}/widget{rest}"


async def owner(world: World, method: str, rest: str, body: object | None = None) -> Any:
    status, reply = await world.call("owner", method, manage(world, rest), body)
    assert status == 200, reply
    return reply


async def live(world: World) -> str:
    """A published assistant that the shop's site may embed. Returns its public key."""
    await ready(world)
    await publish(world)
    settings = await owner(world, "PUT", "/origins", {"origins": [SITE]})
    return str(settings["key"])


async def session(world: World, key: str, origin: str = SITE) -> Response:
    return await world.client.post(f"/v1/widget/{key}/sessions", headers={"origin": origin})


async def token(world: World, key: str) -> str:
    response = await session(world, key)
    assert response.status_code == 200, response.text
    return str(response.json()["token"])


async def say(
    world: World,
    key: str,
    bearer: str,
    words: str,
    *,
    chat: str | None = None,
    message_id: UUID | None = None,
) -> Response:
    headers = {"authorization": f"Bearer {bearer}"}
    if chat:
        headers["x-conversation-key"] = chat
    body = {"message_id": str(message_id or uuid4()), "message": words}
    return await world.client.post(f"/v1/widget/{key}/chat", json=body, headers=headers)


def events(response: Response) -> list[tuple[str, Any]]:
    assert response.status_code == 200, response.text
    found = []
    for block in response.text.split("\n\n"):
        lines = dict(
            line.split(": ", 1) for line in block.split("\n") if line and not line.startswith(":")
        )
        if lines:
            found.append((lines["event"], json.loads(lines["data"])))
    return found


async def rows(world: World, query: Any) -> list[Any]:
    async with get_session_factory()() as db:
        set_tenant(db, world.tenant_id)
        return list((await db.exec(query)).all())


async def test_only_listed_sites_get_a_session(world: World, model: Model) -> None:
    key = await live(world)

    allowed = await session(world, key)
    assert allowed.headers["access-control-allow-origin"] == SITE
    for origin in ("https://evil.example.com", "http://shop.example.com", f"{SITE}:8443"):
        refused = await session(world, key, origin)
        assert refused.status_code == 403
        assert "access-control-allow-origin" not in refused.headers
    preflight = await world.client.options(f"/v1/widget/{key}/sessions", headers={"origin": SITE})
    assert preflight.status_code == 204
    assert preflight.headers["access-control-allow-origin"] == SITE
    assert (await session(world, "pk_live_" + "a" * 32)).status_code == 404

    frame = await world.client.get(f"/embed/{key}")
    assert f"frame-ancestors {SITE}" in frame.headers["content-security-policy"]


async def test_an_unpublished_or_rotated_key_opens_nothing(world: World, model: Model) -> None:
    key = await live(world)
    old = await token(world, key)

    new = (await owner(world, "POST", "/key"))["key"]
    assert new != key and (await session(world, key)).status_code == 404
    assert (await say(world, key, old, "Refunds?")).status_code == 404
    await world.call("owner", "DELETE", manage(world).replace("/widget", "/publishing"))
    assert (await session(world, new)).status_code == 404


async def test_a_reply_streams_and_is_kept(world: World, model: Model) -> None:
    key = await live(world)
    bearer = await token(world, key)

    response = await say(world, key, bearer, "How long do refunds take?")

    said = events(response)
    assert [name for name, _ in said] == ["text", "done"]
    assert said[1][1]["text"] == "Refunds take a week."
    assert set(said[1][1]) == {"message_id", "text"}
    assert "guide.pdf" not in response.text
    assert "chunk" not in response.text and "cost" not in response.text
    chat = response.headers["x-conversation-key"]
    painted = await world.client.get(
        f"/v1/widget/{key}/conversation",
        headers={"authorization": f"Bearer {bearer}", "x-conversation-key": chat},
    )
    assert [m["role"] for m in painted.json()["messages"]] == ["user", "assistant"]
    assert "citations" not in painted.json()["messages"][1]
    assert "guide.pdf" not in painted.text


async def test_every_call_a_visitor_causes_counts_against_the_daily_limit(
    world: World, model: Model
) -> None:
    key = await live(world)
    bearer = await token(world, key)
    before = {r.id for r in await rows(world, select(CreditReservation))}

    events(await say(world, key, bearer, "Refunds?"))

    mine = [r for r in await rows(world, select(CreditReservation)) if r.id not in before]
    assert {r.purpose for r in mine} == {"answer", "embedding", "rerank"}
    assert all(r.from_widget for r in mine)


async def test_the_daily_limit_stops_replies_and_says_nothing_about_credit(
    world: World, model: Model
) -> None:
    key = await live(world)
    bearer = await token(world, key)
    await owner(world, "PUT", "/limit", {"credits": 0})

    said = events(await say(world, key, bearer, "Refunds?"))

    assert [name for name, _ in said] == ["error"]
    assert said[0][1]["unavailable"] is True and "credit" not in said[0][1]["message"]


async def test_a_new_assistant_has_a_daily_limit_without_being_asked(
    world: World, model: Model
) -> None:
    assert (await owner(world, "GET", ""))["daily_limit_credits"] == 200


async def test_the_same_message_sent_again_is_not_answered_or_charged_again(
    world: World, model: Model
) -> None:
    key = await live(world)
    bearer = await token(world, key)
    message_id = uuid4()
    first = await say(world, key, bearer, "Refunds?", message_id=message_id)
    chat = first.headers["x-conversation-key"]
    charged = len(await rows(world, select(CreditReservation)))

    again = await say(world, key, bearer, "Refunds?", chat=chat, message_id=message_id)

    assert events(again)[-1][1]["text"] == events(first)[-1][1]["text"]
    assert len(await rows(world, select(CreditReservation))) == charged
    assert len(await rows(world, select(Message))) == 2


async def test_the_answering_model_sees_earlier_turns_from_our_database(
    world: World, model: Model, streaming: list[list[BaseMessage]]
) -> None:
    key = await live(world)
    bearer = await token(world, key)
    first = await say(world, key, bearer, "Do you refund?")
    chat = first.headers["x-conversation-key"]

    events(await say(world, key, bearer, "And how long?", chat=chat))

    asked = str(streaming[-1][-1].content)
    assert "<user>Do you refund?</user>" in asked
    assert "<assistant>Refunds take a week.</assistant>" in asked


async def test_a_question_without_an_answer_is_told_in_the_assistants_words(
    world: World, model: Model
) -> None:
    key = await live(world)
    bearer = await token(world, key)

    response = await say(world, key, bearer, "What is the weather?")

    said = events(response)
    assert said == [("cannot_answer", {"text": "I can only help with orders."})]
    painted = await world.client.get(
        f"/v1/widget/{key}/conversation",
        headers={
            "authorization": f"Bearer {bearer}",
            "x-conversation-key": response.headers["x-conversation-key"],
        },
    )
    kept = painted.json()["messages"][1]
    assert kept["cannot_answer"] is True and kept["text"] == "I can only help with orders."


async def test_an_idle_conversation_is_not_resumed(world: World, model: Model) -> None:
    key = await live(world)
    bearer = await token(world, key)
    chat = (await say(world, key, bearer, "Refunds?")).headers["x-conversation-key"]
    async with get_session_factory()() as db:
        set_tenant(db, world.tenant_id)
        await (await db.connection()).execute(
            text("UPDATE conversations SET last_message_at = now() - interval '31 min'")
        )
        await db.commit()

    later = await say(world, key, bearer, "Refunds?", chat=chat)

    assert later.headers["x-conversation-key"] != chat
    assert len(await rows(world, select(Conversation))) == 2


async def test_chats_end_and_cannot_overlap(
    world: World, model: Model, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "widget_turns_per_conversation", 1)
    key = await live(world)
    bearer = await token(world, key)
    chat = (await say(world, key, bearer, "Refunds?")).headers["x-conversation-key"]

    full = await say(world, key, bearer, "And?", chat=chat)
    assert full.status_code == 409 and "new chat" in full.json()["detail"]
    async with get_session_factory()() as db:
        set_tenant(db, world.tenant_id)
        await (await db.connection()).execute(
            text("UPDATE conversations SET answering_since = now()")
        )
        await db.commit()
    busy = await say(world, key, bearer, "And?", chat=chat)
    assert busy.status_code == 409 and "still" in busy.json()["detail"]


async def test_requests_are_limited(
    world: World, model: Model, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = await live(world)
    bearer = await token(world, key)
    monkeypatch.setattr(get_settings(), "widget_messages_per_minute", 1)
    assert (await say(world, key, bearer, "Refunds?")).status_code == 200
    assert (await say(world, key, bearer, "Refunds?")).status_code == 429
    assert (await say(world, key, bearer, "x" * 2001)).status_code == 422
    assert (await say(world, key, bearer, "x" * 20_000)).status_code == 413
    assert (await say(world, key, "wrong", "Refunds?")).status_code == 401


async def test_the_answer_is_finished_and_saved_when_nobody_is_listening(
    world: World, model: Model
) -> None:
    key = await live(world)
    bearer = await token(world, key)
    service = world_service()
    visitor = await service.authenticate(key, bearer)

    await service.start_reply(visitor, uuid4(), "Refunds?", None, "1.2.3.4")  # never read
    await stream.drain()

    saved = await rows(world, select(Message).order_by(col(Message.created_at)))
    assert [(m.role, m.status) for m in saved] == [("user", "complete"), ("assistant", "complete")]


def world_service() -> Any:
    from widget.dependencies import widget_service

    return widget_service()


async def test_the_contact_form_makes_a_ticket_the_business_sees(
    world: World, model: Model
) -> None:
    key = await live(world)
    headers = {"authorization": f"Bearer {await token(world, key)}"}
    body = {"email": "a@b.example", "question": "Where is my parcel?"}

    sent = await world.client.post(f"/v1/widget/{key}/tickets", json=body, headers=headers)

    assert sent.status_code == 201, sent.text
    [ticket] = await owner(world, "GET", "/tickets")
    assert ticket["email"] == "a@b.example" and ticket["status"] == "open"
    closed = await owner(world, "PUT", f"/tickets/{ticket['id']}", {"status": "closed"})
    assert closed["status"] == "closed"
    assert (await rows(world, select(Ticket)))[0].status == "closed"
    viewer, _ = await world.call("viewer", "GET", manage(world, "/tickets"))
    assert viewer == 403  # it holds people's email addresses


async def test_sites_are_stored_as_a_browser_would_send_them(world: World, model: Model) -> None:
    saved = await owner(
        world, "PUT", "/origins", {"origins": ["HTTPS://Shop.Example.com:443/", SITE]}
    )
    assert saved["origins"] == [SITE]
    for bad in ("shop.example.com", f"{SITE}/path", "https://*.example.com", "ftp://x.com"):
        status, _ = await world.call("owner", "PUT", manage(world, "/origins"), {"origins": [bad]})
        assert status == 422, bad


async def test_old_conversations_are_deleted(world: World, model: Model) -> None:
    key = await live(world)
    events(await say(world, key, await token(world, key), "Refunds?"))
    async with get_session_factory()() as db:
        set_tenant(db, world.tenant_id)
        await (await db.connection()).execute(
            text("UPDATE conversations SET last_message_at = now() - interval '31 days'")
        )
        await db.commit()

    await tasks.delete_old(get_session_factory())

    assert await rows(world, select(Conversation)) == []
    assert await rows(world, select(Message)) == []


async def test_older_turns_are_summarized_once_a_chat_is_long(
    world: World, model: Model, streaming: list[list[BaseMessage]]
) -> None:
    key = await live(world)
    bearer = await token(world, key)
    chat = None
    for turn in range(6):
        said = await say(world, key, bearer, f"Question {turn}?", chat=chat)
        chat = said.headers["x-conversation-key"]
        events(said)
        await stream.drain()  # the summary is made after the reply

    [conversation] = await rows(world, select(Conversation))
    assert conversation.summary == "They asked about refunds." and conversation.summarized > 0
    asked = str(streaming[-1][-1].content)
    assert "<summary>They asked about refunds.</summary>" in asked
    assert "Question 0?" not in asked
    summaries = await rows(
        world, select(CreditReservation).where(col(CreditReservation.purpose) == "summary")
    )
    assert summaries and all(r.from_widget for r in summaries)


async def test_refused_requests_do_not_use_up_what_other_visitors_share(world: World) -> None:
    shared = f"shared:{uuid4()}"
    rules: tuple[tuple[str, int, rate_limits.Window], ...] = (
        (f"mine:{uuid4()}", 1, "hour"),
        (shared, 100, "hour"),
    )
    sessions = get_session_factory()
    await rate_limits.limit(sessions, *rules)
    for _ in range(3):
        with pytest.raises(TooManyRequestsError):
            await rate_limits.limit(sessions, *rules)

    async with sessions() as db:
        assert await rate_limits.count_hit(db, shared) == 2  # one allowed, then this one


async def test_replies_being_written_are_capped_for_each_assistant(
    world: World, model: Model, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "widget_max_replies_per_assistant", 1)
    key = await live(world)
    service = world_service()
    visitor = await service.authenticate(key, await token(world, key))

    results = await asyncio.gather(
        *(service.start_reply(visitor, uuid4(), "Refunds?", None, "1.2.3.4") for _ in range(3)),
        return_exceptions=True,
    )
    await stream.drain()

    assert sum(isinstance(r, TooManyRequestsError) for r in results) == 2
    assert stream.running() == 0


async def test_a_reply_that_cannot_be_saved_frees_the_chat(
    world: World, model: Model, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = await live(world)
    bearer = await token(world, key)

    async def broken(*args: Any) -> None:
        raise OSError

    with monkeypatch.context() as patch:
        patch.setattr(WidgetService, "_save", broken)
        first = await say(world, key, bearer, "Refunds?")
    chat = first.headers["x-conversation-key"]

    assert events(first)[-1][0] == "error"
    assert events(await say(world, key, bearer, "Again?", chat=chat))[-1][0] == "done"


async def test_a_reply_that_takes_too_long_ends_before_its_claim_does(
    world: World, model: Model, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = await live(world)
    bearer = await token(world, key)
    monkeypatch.setattr("widget.service.REPLY_SECONDS", 0)

    said = events(await say(world, key, bearer, "Refunds?"))

    assert [name for name, _ in said] == ["error"]


async def test_a_retry_of_a_first_message_does_not_start_a_second_chat(
    world: World, model: Model
) -> None:
    key = await live(world)
    bearer = await token(world, key)
    sent = uuid4()

    first = await say(world, key, bearer, "Refunds?", message_id=sent)
    await stream.drain()
    # The reply's headers never arrived, so the widget has no conversation key to send.
    again = await say(world, key, bearer, "Refunds?", message_id=sent)

    assert events(again)[-1][1]["message_id"] == events(first)[-1][1]["message_id"]
    assert len(await rows(world, select(Conversation))) == 1
    assert again.headers["x-conversation-key"] != first.headers["x-conversation-key"]
