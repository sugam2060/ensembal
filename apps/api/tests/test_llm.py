"""The metered model wrapper, with a fake model and a fake ledger."""

import asyncio
import gc
import logging
from typing import Any
from uuid import uuid4

import httpx
import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from pydantic import SecretStr

from billing import ledger
from billing.money import Price, Usage
from core import tracing
from core.config import Settings
from core.errors import InsufficientCreditError
from llm import factory, metered
from llm.tokens import IMAGE_TOKENS, input_bound, usage_of

PRICE = Price(input=2000, output=10000, cached_input=100, cache_write=2500)


class Books:
    """Stands in for billing.ledger and records the order of events."""

    def __init__(self, *, funded: bool = True) -> None:
        self.funded = funded
        self.events: list[Any] = []

    async def hold(self, sessions: Any, payer: Any, **kwargs: Any) -> Any:
        if not self.funded:
            raise InsufficientCreditError("not enough credit")
        self.events.append(("hold", kwargs["amount"]))
        return uuid4()

    async def settle(self, sessions: Any, tenant_id: Any, reservation: Any, usage: Any) -> None:
        self.events.append(("settle", usage))


class FakeModel:
    def __init__(self, books: Books, reply: AIMessage | Exception) -> None:
        self.books, self.reply = books, reply

    async def ainvoke(self, messages: Any) -> AIMessage:
        self.books.events.append("call")
        await asyncio.sleep(0.01)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


def reply(**details: int) -> AIMessage:
    return AIMessage(
        content="hi",
        usage_metadata={
            "input_tokens": 100,
            "output_tokens": 7,
            "total_tokens": 107,
            "input_token_details": details,
        },
    )


def chat(books: Books, answer: AIMessage | Exception, monkeypatch: Any) -> metered.MeteredChat:
    monkeypatch.setattr(ledger, "hold", books.hold)
    monkeypatch.setattr(ledger, "settle", books.settle)
    return metered.MeteredChat(
        model=FakeModel(books, answer),  # type: ignore[arg-type]
        sessions=None,  # type: ignore[arg-type]
        payer=ledger.Payer(uuid4(), uuid4()),
        model_id="claude-sonnet-5-6",
        price=PRICE,
        max_output=1000,
        purpose="answer",
    )


pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def test_hold_then_call_then_settle(monkeypatch: Any) -> None:
    books = Books()

    await chat(books, reply(cache_read=40), monkeypatch).invoke([HumanMessage("hello")])

    assert [e if isinstance(e, str) else e[0] for e in books.events] == ["hold", "call", "settle"]
    assert books.events[-1][1] == Usage(input=100, output=7, cached=40)


async def test_without_credit_the_model_is_never_called(monkeypatch: Any) -> None:
    books = Books(funded=False)

    with pytest.raises(InsufficientCreditError):
        await chat(books, reply(), monkeypatch).invoke([HumanMessage("hello")])

    assert books.events == []


class Rejected(Exception):
    status_code = 400


class Overloaded(Exception):
    status_code = 529


def unreachable() -> Exception:
    error = RuntimeError("connection error")
    error.__cause__ = httpx.ConnectError("refused")
    return error


@pytest.mark.parametrize("error", [Rejected(), unreachable()])
async def test_a_call_that_cannot_have_been_billed_releases_the_hold(
    error: Exception, monkeypatch: Any
) -> None:
    books = Books()

    with pytest.raises(type(error)):
        await chat(books, error, monkeypatch).invoke([HumanMessage("x")])

    assert books.events[-1] == ("settle", None)


@pytest.mark.parametrize("error", [TimeoutError(), ConnectionResetError(), Overloaded()])
async def test_a_call_that_may_have_been_billed_keeps_the_hold(
    error: Exception, monkeypatch: Any
) -> None:
    books = Books()

    with pytest.raises(type(error)):
        await chat(books, error, monkeypatch).invoke([HumanMessage("x")])

    assert [e if isinstance(e, str) else e[0] for e in books.events] == ["hold", "call"]


async def test_shutdown_waits_for_calls_to_settle(monkeypatch: Any) -> None:
    books = Books()
    call = asyncio.create_task(chat(books, reply(), monkeypatch).invoke([HumanMessage("x")]))
    await asyncio.sleep(0.005)
    call.cancel()

    await metered.drain()

    assert books.events[-1][0] == "settle"


async def test_a_disconnected_caller_is_still_charged(monkeypatch: Any) -> None:
    books = Books()
    call = asyncio.create_task(chat(books, reply(), monkeypatch).invoke([HumanMessage("x")]))
    await asyncio.sleep(0.005)

    call.cancel()
    await asyncio.sleep(0.05)

    assert books.events[-1][0] == "settle"


async def test_a_failure_nobody_waits_for_is_not_logged_with_its_message(
    monkeypatch: Any, caplog: pytest.LogCaptureFixture
) -> None:
    books = Books()
    failing = chat(books, ValueError("visitor wrote 4111"), monkeypatch)
    call = asyncio.create_task(failing.invoke([HumanMessage("x")]))
    await asyncio.sleep(0.005)
    call.cancel()

    with caplog.at_level(logging.INFO):
        await metered.drain()
        await asyncio.sleep(0)
        del call
        gc.collect()

    assert "4111" not in caplog.text
    assert "model call failed: ValueError" in caplog.text


async def test_a_broken_tracer_does_not_break_a_paid_call(monkeypatch: Any) -> None:
    def broken() -> None:
        raise ValueError("bad LANGFUSE_TIMEOUT")

    monkeypatch.setattr(tracing, "get_tracer", broken)
    books = Books()

    await chat(books, reply(), monkeypatch).invoke([HumanMessage("x")])
    tracing.flush_traces()

    assert books.events[-1][0] == "settle"


def test_the_input_bound_counts_bytes_and_images() -> None:
    plain = input_bound([SystemMessage("abc"), HumanMessage("नमस्ते")], tools=[])
    image = {"type": "image", "base64": "A" * 1_000_000, "mime_type": "image/png"}
    pictured = input_bound([HumanMessage(content=[image])], tools=[])

    assert plain >= 3 + len("नमस्ते".encode())
    assert IMAGE_TOKENS <= pictured < IMAGE_TOKENS + 2000


def test_cache_writes_are_counted_whichever_way_they_are_reported() -> None:
    assert usage_of(reply(cache_creation=30)) == Usage(input=100, output=7, cache_write=30)
    split = reply(cache_creation=0, ephemeral_5m_input_tokens=30)
    assert usage_of(split) == Usage(input=100, output=7, cache_write=30)
    assert usage_of(AIMessage(content="no usage")) is None


@pytest.mark.parametrize(
    ("provider", "model"), [("anthropic", "claude-sonnet-5-6"), ("openai", "gpt-6.2-sol")]
)
def test_both_providers_accept_the_settings(provider: str, model: str, monkeypatch: Any) -> None:
    """Building a client sends nothing. It catches a renamed or rejected parameter."""
    settings = Settings(anthropic_api_key=SecretStr("test"), openai_api_key=SecretStr("test"))
    monkeypatch.setattr(factory, "get_settings", lambda: settings)

    client = factory.chat_client(provider, model, max_output=2048, effort="low")

    assert client.max_tokens == 2048  # type: ignore[attr-defined]
    assert client.max_retries == 0  # type: ignore[attr-defined]
