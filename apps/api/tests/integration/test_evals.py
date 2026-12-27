"""Writing, generating and running test cases, with a stand-in for every provider.

RAGAS itself runs: only the model behind it is a stand-in.
"""

import json
import re
from collections.abc import AsyncIterator, Sequence
from typing import Any
from uuid import UUID

import pytest
from langchain_core.messages import AIMessage, BaseMessage
from pydantic import SecretStr
from sqlmodel import col, select
from tests.integration.api_helpers import World, running, seed_world
from tests.integration.credit_helpers import CREDIT
from tests.integration.test_retrieval import (
    NEAR,
    OpenAI,
    Voyage,
    add_document,
    holds,
    no_waiting,
    use_voyage,
)

from billing.operator import grant
from billing.service import CreditService
from core.config import get_settings
from database.db_engine import get_session_factory, set_tenant
from database.schema import AssistantVersion, EvalCase, EvalCaseSource
from llm import factory
from workspaces.schemas import Tuning

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("database")]

FACT = "Refunds take a week."


def message(content: str = "", *calls: tuple[str, dict[str, str]]) -> AIMessage:
    return AIMessage(
        content=content,
        tool_calls=[{"name": n, "args": a, "id": f"c{i}"} for i, (n, a) in enumerate(calls)],
        usage_metadata={"input_tokens": 100, "output_tokens": 10, "total_tokens": 110},
    )


class Model:
    """Agent, judge and case writer in one, going by what it is asked for."""

    def __init__(self) -> None:
        self.cases: list[dict[str, Any]] = []
        self.judged: list[str] = []
        self.answer_is_right = True
        self.context_is_relevant = True
        self.advice: dict[str, Any] = {
            "summary": "It does not say how long.",
            "cases": [{"number": 1, "explanation": "The answer left out the time."}],
            "instructions": "Always say how long something takes.",
        }
        self.asked_for_advice: list[str] = []
        self.voyage: Voyage

    def bind_tools(self, tools: Sequence[Any]) -> "Model":
        return self

    async def ainvoke(self, messages: list[BaseMessage]) -> AIMessage:
        last = str(messages[-1].content)
        if str(messages[0].content).startswith("You are a support assistant"):
            if "weather" in last:
                return message("", ("cannot_answer", {"reply": "I can only help with orders."}))
            return message("Refunds take a week [1].")
        shape = json.loads(last.rsplit("nothing else:\n", 1)[1])["title"]
        self.judged.append(shape)
        if shape == "Advice":
            self.asked_for_advice.append(last)
        replies: dict[str, Any] = {
            "Items": {"cases": self.cases},
            "Advice": self.advice,
            "Improved": {"question": "How long do refunds take?", "reference_answer": "A week."},
            "ContextPrecisionOutput": {"reason": "r", "verdict": 1},
            "ContextRecallOutput": {
                "classifications": [
                    {"statement": "s", "reason": "r", "attributed": int(self.context_is_relevant)}
                ]
            },
            "StatementGeneratorOutput": {"statements": ["Refunds take a week."]},
            "NLIStatementOutput": {"statements": [{"statement": "s", "reason": "r", "verdict": 1}]},
            "WorkflowOutput": {"user_goal": "g", "end_state": "told a week"},
            "CompareOutcomeOutput": {
                "reason": "r",
                "verdict": "1" if self.answer_is_right else "0",
            },
        }
        return message(json.dumps(replies[shape]))


@pytest.fixture
def model(monkeypatch: pytest.MonkeyPatch) -> Model:
    fake, openai = Model(), OpenAI()
    monkeypatch.setattr(get_settings(), "openai_api_key", SecretStr("test"))
    monkeypatch.setattr(get_settings(), "anthropic_api_key", SecretStr("test"))
    monkeypatch.setattr(factory, "AsyncOpenAI", lambda **_: openai)
    monkeypatch.setattr(factory, "chat_client", lambda *args, **kwargs: fake)
    fake.voyage = use_voyage(monkeypatch, Voyage())
    return fake


@pytest.fixture
async def world() -> AsyncIterator[World]:
    seeded = await seed_world()
    url = get_settings().migration_database_url
    assert url is not None
    await grant(url.get_secret_value(), seeded.tenant_id, 500 * CREDIT, "test")
    async with get_session_factory()() as session:
        set_tenant(session, seeded.tenant_id)
        await CreditService().allocate(
            session, seeded.tenant_id, seeded.first, 500 * CREDIT, "test"
        )
    async with get_session_factory()() as session:
        set_tenant(session, seeded.tenant_id)
        session.add(
            AssistantVersion(
                tenant_id=seeded.tenant_id,
                assistant_id=seeded.first,
                number=1,
                status="draft",
                instructions="",
                model="claude-sonnet-5-6",
                retrieval_settings=Tuning().model_dump(),
            )
        )
        await session.commit()
    async with running(seeded) as ready:
        yield ready


def path(world: World, rest: str = "") -> str:
    return f"/v1/tenants/{world.tenant_id}/assistants/{world.first}/evals{rest}"


async def call(
    world: World, method: str, rest: str, body: object | None = None, *, expect: int = 200
) -> Any:
    status, reply = await world.call("editor", method, path(world, rest), body)
    assert status == expect, reply
    return reply


def case(question: str, suite: str = "agent", **fields: Any) -> dict[str, Any]:
    return {"suite": suite, "question": question, "reference_answer": "A week.", **fields}


async def document(world: World) -> UUID:
    return await add_document(world.tenant_id, world.first, "guide.pdf", ("ready", [(FACT, NEAR)]))


def written(category: str, quote: str = FACT) -> dict[str, Any]:
    return {
        "category": category,
        "question": f"A {category} question?",
        "reference_answer": "A week.",
        "quotes": [{"passage": 1, "quote": quote}],
    }


async def generate(world: World, suite: str = "rag", count: int = 3) -> Any:
    body = {"suite": suite, "count": count}
    return await call(world, "POST", "/cases/generate", body)


async def run(world: World, suite: str) -> Any:
    started = await call(world, "POST", "/runs", {"suite": suite}, expect=201)
    assert started["status"] == "queued"
    await world.deliver()
    return await call(world, "GET", f"/runs/{started['id']}")


async def test_generated_cases_wait_for_a_person_and_invented_quotes_are_dropped(
    world: World, model: Model
) -> None:
    await document(world)
    model.cases = [written("exact_terms"), written("paraphrase", "Never written.")]

    made = await generate(world)

    assert made["dropped"] == 1 and made["cost_nanos"] > 0
    [draft] = made["cases"]
    assert draft["status"] == "draft" and draft["sources"][0]["quote"] == FACT
    nothing = await call(world, "POST", "/runs", {"suite": "rag"}, expect=409)
    assert "approve" in nothing["detail"]
    assert await call(world, "POST", "/cases/approve", {"case_ids": [draft["id"]]}) == {
        "approved": 1
    }


async def test_a_retrieval_run_scores_every_case(world: World, model: Model) -> None:
    await document(world)
    model.cases = [written("exact_terms")]
    [draft] = (await generate(world))["cases"]
    await call(world, "POST", "/cases/approve", {"case_ids": [draft["id"]]})

    report = await run(world, "rag")

    assert report["status"] == "completed", report
    assert report["gate_passed"] is False and report["pass_count"] == 1  # one case is too few
    [result] = report["results"]
    assert result["scores"] == {
        "recall": 1.0,
        "mrr": 1.0,
        "context_precision": pytest.approx(1.0),
        "context_recall": 1.0,
    }
    assert result["cost_nanos"] > 0 and report["cost_nanos"] == result["cost_nanos"]
    paid = [purpose for purpose, state in await holds(world.tenant_id) if state == "settled"]
    assert paid.count("judge") == 2


async def test_an_agent_run_judges_answers_and_refusals_and_gates(
    world: World, model: Model
) -> None:
    await document(world)
    await call(world, "POST", "/cases", case("How long do refunds take?"), expect=201)
    await call(
        world,
        "POST",
        "/cases",
        case("What is the weather?", expected="cannot_answer", critical=True),
        expect=201,
    )

    report = await run(world, "agent")

    assert report["status"] == "completed", report
    assert [r["passed"] for r in report["results"]] == [True, True]
    assert report["results"][0]["scores"]["faithfulness"] == 1.0
    assert report["gate_passed"] is False  # two cases are too few to publish on
    assert "needs 20" in report["gate_reasons"][0]


async def test_a_wrong_answer_fails_and_a_person_can_disagree(world: World, model: Model) -> None:
    await document(world)
    model.answer_is_right = False
    await call(world, "POST", "/cases", case("Refunds?"), expect=201)

    report = await run(world, "agent")

    [result] = report["results"]
    assert result["passed"] is False and report["pass_count"] == 0
    rest = f"/runs/{report['id']}/results/{result['case_id']}"
    await call(world, "PUT", rest, {"agrees": False}, expect=204)
    assert await call(world, "GET", "/agreement?suite=agent") == {"labelled": 1, "agreed": 0}


async def test_running_out_of_credit_stops_and_resuming_pays_only_for_the_rest(
    world: World, model: Model, monkeypatch: pytest.MonkeyPatch
) -> None:
    await document(world)
    await call(world, "POST", "/cases", case("How long do refunds take?"), expect=201)
    await call(world, "POST", "/cases", case("And card refunds?"), expect=201)
    started = await call(world, "POST", "/runs", {"suite": "agent"}, expect=201)
    spare = 0

    async def spend(amount: int) -> None:
        nonlocal spare
        async with get_session_factory()() as session:
            set_tenant(session, world.tenant_id)
            service = CreditService()
            spare = await service.available(session, world.first)
            await service.allocate(session, world.tenant_id, world.first, amount - spare, "test")

    await spend(0)
    await world.deliver()

    stopped = await call(world, "GET", f"/runs/{started['id']}")
    assert stopped["status"] == "failed" and stopped["error"] == "insufficient_credit"
    await call(world, "POST", f"/runs/{started['id']}/resume", expect=402)

    async with get_session_factory()() as session:
        set_tenant(session, world.tenant_id)
        await CreditService().allocate(session, world.tenant_id, world.first, 500 * CREDIT, "test")
    await call(world, "POST", f"/runs/{started['id']}/resume")
    await world.deliver()

    done = await call(world, "GET", f"/runs/{started['id']}")
    assert done["status"] == "completed" and done["done"] == 2
    answers = [p for p, _ in await holds(world.tenant_id) if p == "answer"]
    assert len(answers) == 4  # for each question, one call to search and one to answer


async def test_a_run_that_cannot_be_afforded_does_not_start(world: World, model: Model) -> None:
    await call(world, "POST", "/cases", case("Refunds?"), expect=201)
    async with get_session_factory()() as session:
        set_tenant(session, world.tenant_id)
        service = CreditService()
        have = await service.available(session, world.first)
        await service.allocate(session, world.tenant_id, world.first, 1 - have, "test")

    await call(world, "POST", "/runs", {"suite": "agent"}, expect=402)


async def test_a_suite_holds_fifty_cases(world: World, model: Model) -> None:
    async with get_session_factory()() as session:
        set_tenant(session, world.tenant_id)
        session.add_all(
            EvalCase(
                tenant_id=world.tenant_id,
                assistant_id=world.first,
                suite="rag",
                question=f"q{i}",
                expected="answer",
                origin="manual",
            )
            for i in range(50)
        )
        await session.commit()

    await call(world, "POST", "/cases", case("one more", "rag"), expect=409)
    await call(world, "POST", "/cases/generate", {"suite": "rag", "count": 1}, expect=409)
    await call(world, "POST", "/cases/generate", {"suite": "rag", "count": 11}, expect=422)
    await call(world, "POST", "/cases", case("the other tab is free"), expect=201)


async def test_improving_suggests_and_saves_nothing(world: World, model: Model) -> None:
    await document(world)

    better = await call(world, "POST", "/cases/improve", case("refund how long"))

    assert better["question"] == "How long do refunds take?" and better["cost_nanos"] > 0
    assert (await call(world, "GET", "/cases?suite=agent"))["cases"] == []


async def test_deleting_a_document_takes_its_quotes_and_retires_its_cases(
    world: World, model: Model
) -> None:
    document_id = await document(world)
    model.cases = [written("exact_terms")]
    await generate(world)

    status, _ = await world.call(
        "editor",
        "DELETE",
        path(world).removesuffix("/evals") + f"/documents/{document_id}",
    )

    assert status == 204
    assert (await call(world, "GET", "/cases?suite=rag"))["cases"] == []
    async with get_session_factory()() as session:
        set_tenant(session, world.tenant_id)
        left = await session.exec(
            select(EvalCaseSource).where(col(EvalCaseSource.document_id) == document_id)
        )
        assert left.all() == []


async def test_a_judge_that_cannot_be_read_stops_the_run_without_a_verdict(
    world: World, model: Model, monkeypatch: pytest.MonkeyPatch
) -> None:
    await document(world)
    await call(world, "POST", "/cases", case("Refunds?"), expect=201)
    spoken = model.ainvoke

    async def nonsense(messages: list[BaseMessage]) -> AIMessage:
        if re.search("nothing else:", str(messages[-1].content)):
            return message("secret nonsense")
        return await spoken(messages)

    monkeypatch.setattr(model, "ainvoke", nonsense)

    report = await run(world, "agent")

    assert report["status"] == "failed" and report["error"] == "cases_failed"
    assert report["gate_passed"] is None
    assert "secret" not in json.dumps(report)


@pytest.mark.parametrize("change", ["removed", "edited", "document"])
async def test_a_run_gives_no_verdict_on_what_changed_under_it(
    world: World, model: Model, change: str
) -> None:
    await document(world)
    made = await call(world, "POST", "/cases", case("Refunds?", critical=True), expect=201)
    await call(world, "POST", "/cases", case("And card refunds?"), expect=201)
    started = await call(world, "POST", "/runs", {"suite": "agent"}, expect=201)

    if change == "removed":
        await call(world, "DELETE", f"/cases/{made['id']}", expect=204)
    elif change == "edited":
        await call(world, "PUT", f"/cases/{made['id']}", case("An easier one?"))
    else:
        await add_document(world.tenant_id, world.first, "new.pdf", ("ready", [("x", NEAR)]))
    await world.deliver()

    report = await call(world, "GET", f"/runs/{started['id']}")
    assert report["status"] == "failed" and report["gate_passed"] is None
    assert report["error"].endswith("_changed")
    await call(world, "POST", f"/runs/{started['id']}/resume", expect=409)


async def test_a_provider_that_is_down_is_not_paid_for_every_case(
    world: World, model: Model, monkeypatch: pytest.MonkeyPatch
) -> None:
    await document(world)
    for i in range(5):
        await call(world, "POST", "/cases", case(f"Refunds {i}?"), expect=201)
    asked = 0

    async def down(messages: list[BaseMessage]) -> AIMessage:
        nonlocal asked
        asked += 1
        raise TimeoutError

    monkeypatch.setattr(model, "ainvoke", down)

    report = await run(world, "agent")

    assert report["error"] == "cases_failed" and asked == 3


@pytest.mark.parametrize(("supported", "passes"), [(1, True), (0, False)])
async def test_a_quote_that_was_missed_passes_if_the_passages_still_hold_the_answer(
    world: World, model: Model, monkeypatch: pytest.MonkeyPatch, supported: int, passes: bool
) -> None:
    document_id = await document(world)
    made = await call(world, "POST", "/cases", case("Refunds?", "rag"), expect=201)
    async with get_session_factory()() as session:
        set_tenant(session, world.tenant_id)
        session.add(
            EvalCaseSource(
                tenant_id=world.tenant_id,
                case_id=UUID(made["id"]),
                document_id=document_id,
                quote="words that no passage holds",
            )
        )
        await session.commit()
    answering = model.ainvoke

    async def judged(messages: list[BaseMessage]) -> AIMessage:
        if "ContextRecallOutput" not in str(messages[-1].content):
            return await answering(messages)
        verdict = {"statement": "s", "reason": "r", "attributed": supported}
        return message(json.dumps({"classifications": [verdict]}))

    monkeypatch.setattr(model, "ainvoke", judged)

    [result] = (await run(world, "rag"))["results"]

    assert result["scores"]["recall"] == 0.0
    assert result["passed"] is passes


@pytest.mark.parametrize("suite", ["rag", "agent"])
async def test_a_run_waits_out_a_rate_limit_longer_than_chat_would(
    world: World, model: Model, monkeypatch: pytest.MonkeyPatch, suite: str
) -> None:
    waited = no_waiting(monkeypatch)
    await document(world)
    await call(world, "POST", "/cases", case("Refunds?", suite), expect=201)
    model.voyage.rate_limited = 3

    [result] = (await run(world, suite))["results"]

    assert result["passed"] is True
    assert waited == [20, 30, 40]


@pytest.mark.parametrize("wanted", [False, True])
async def test_eval_text_reaches_tracing_only_if_the_operator_asks(
    world: World, model: Model, monkeypatch: pytest.MonkeyPatch, wanted: bool
) -> None:
    from evals import runner

    if wanted:
        monkeypatch.setattr(get_settings(), "eval_trace_text", True)
    asked: list[bool] = []
    real = factory.metered_chat

    async def spied(*args: Any, **kwargs: Any) -> Any:
        asked.append(kwargs["trace_text"])
        return await real(*args, **kwargs)

    monkeypatch.setattr(runner, "metered_chat", spied)
    await document(world)
    await call(world, "POST", "/cases", case("Refunds?"), expect=201)

    await run(world, "agent")

    assert asked == [wanted]
