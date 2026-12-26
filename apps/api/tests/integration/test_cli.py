"""The command line, and a fake model's call held, settled and traced."""

from typing import Any

import pytest
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage, HumanMessage
from sqlmodel import select
from tests.integration.credit_helpers import CREDIT, funded_account, money

import cli
from billing import ledger
from core import tracing
from database.db_engine import get_session_factory, set_tenant
from database.schema import CreditReservation
from llm import factory

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("database")]


class Tracer:
    """Records what would be sent to Langfuse."""

    def __init__(self) -> None:
        self.sent: dict[str, Any] = {}

    def start_observation(self, **fields: Any) -> "Tracer":
        self.sent.update(fields)
        return self

    def update(self, **fields: Any) -> None:
        self.sent.update(fields)

    def end(self) -> None:
        self.sent["ended"] = True

    def flush(self) -> None:
        self.sent["flushed"] = True


async def test_a_test_call_is_held_settled_and_traced(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    tenant_id, (assistant,) = await funded_account(10, "A")
    reply = AIMessage(
        content="ready",
        usage_metadata={"input_tokens": 1000, "output_tokens": 100, "total_tokens": 1100},
    )
    fake = FakeMessagesListChatModel(responses=[reply])
    monkeypatch.setattr(factory, "chat_client", lambda *args, **kwargs: fake)
    tracer = Tracer()
    monkeypatch.setattr(tracing, "get_tracer", lambda: tracer)

    await cli.main(["allocate", str(tenant_id), str(assistant), "5"])
    await cli.main(["test-call", str(tenant_id), str(assistant)])
    await cli.main(["balance", str(tenant_id)])

    cost = 1000 * 2000 + 100 * 10000
    assert (await money(tenant_id))[2][assistant] == (5 * CREDIT - cost, 0)
    async with get_session_factory()() as session:
        set_tenant(session, tenant_id)
        row = (await session.exec(select(CreditReservation))).one()
        assert (row.status, row.actual_nanos) == ("settled", cost)
    assert tracer.sent["ended"] and tracer.sent["flushed"]
    assert tracer.sent["cost_details"] == {"total": cost / 1e9}
    assert tracer.sent["output"] == "ready"  # a test call may send its text
    assert "5" in capsys.readouterr().out


async def test_a_visitors_call_never_sends_text(monkeypatch: pytest.MonkeyPatch) -> None:
    tenant_id, (assistant,) = await funded_account(10, "A")
    await cli.main(["allocate", str(tenant_id), str(assistant), "5"])
    reply = AIMessage(content="secret answer")
    fake = FakeMessagesListChatModel(responses=[reply])
    monkeypatch.setattr(factory, "chat_client", lambda *args, **kwargs: fake)
    tracer = Tracer()
    monkeypatch.setattr(tracing, "get_tracer", lambda: tracer)

    chat = await factory.metered_chat(
        get_session_factory(),
        ledger.Payer(tenant_id, assistant),
        "claude-sonnet-5-6",
        purpose="answer",
        max_output=2000,
        effort="low",
        from_widget=True,
        trace_text=True,  # asked for by mistake: the widget wins
    )
    await chat.invoke([HumanMessage("secret question")])

    assert "secret" not in str(tracer.sent)
