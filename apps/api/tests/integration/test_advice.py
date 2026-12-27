"""Why a run's cases failed, the change suggested for them, and applying it."""

from typing import Any
from uuid import UUID

import pytest
from langchain_core.messages import AIMessage, BaseMessage
from sqlmodel import select
from tests.integration.api_helpers import World
from tests.integration.test_evals import Model, call, case, document, model, run, world
from tests.integration.test_reruns import set_balance, set_instructions
from tests.integration.test_retrieval import holds

from core.errors import InsufficientCreditError
from database.db_engine import get_session_factory, set_tenant
from database.schema import AssistantVersion, EvalAdvice
from evals import advisor
from workspaces.service import draft_version_id

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("database")]

__all__ = ["model", "world"]  # fixtures

QUESTION = "How long do refunds take?"


async def draft(world: World) -> AssistantVersion:
    async with get_session_factory()() as session:
        set_tenant(session, world.tenant_id)
        version_id = await draft_version_id(session, world.first)
        found = await session.get(AssistantVersion, version_id)
        assert found is not None
        return found


async def failing_run(world: World, model: Model, suite: str = "agent") -> Any:
    await document(world)
    model.answer_is_right = False
    model.context_is_relevant = False
    await call(world, "POST", "/cases", case(QUESTION, suite), expect=201)
    return await run(world, suite)


async def advised(world: World) -> int:
    return sum(purpose == "advice" for purpose, _ in await holds(world.tenant_id))


def apply_path(report: Any) -> str:
    return f"/runs/{report['id']}/advice/apply"


async def test_a_run_with_failures_arrives_with_reasons_and_a_suggestion(
    world: World, model: Model
) -> None:
    report = await failing_run(world, model)

    assert report["status"] == "completed" and report["analysing"] is False
    [result] = report["results"]
    assert result["cause"] == "wrong_answer"
    assert result["advice"] == "The answer left out the time."
    advice = report["advice"]
    assert advice["status"] == "done" and advice["cost_nanos"] > 0
    assert advice["instructions"] == "Always say how long something takes."
    assert advice["current_instructions"] == "" and advice["tuning"] == {}
    assert advice["retry_cases"] == 1 and advice["retry_nanos"] > 0 and advice["stale"] is False
    assert await advised(world) == 1
    assert (await draft(world)).instructions == ""  # nothing is changed without a person


async def test_a_run_with_nothing_wrong_is_not_analysed(world: World, model: Model) -> None:
    await document(world)
    await call(world, "POST", "/cases", case(QUESTION), expect=201)

    report = await run(world, "agent")

    assert report["advice"] is None and await advised(world) == 0


async def test_cases_that_could_not_run_cost_no_analysis(
    world: World, model: Model, monkeypatch: pytest.MonkeyPatch
) -> None:
    await document(world)
    await call(world, "POST", "/cases", case(QUESTION), expect=201)

    async def down(messages: list[BaseMessage]) -> AIMessage:
        raise TimeoutError

    monkeypatch.setattr(model, "ainvoke", down)

    report = await run(world, "agent")

    [result] = report["results"]
    assert result["cause"] == "did_not_run" and "too long" in result["judge_reason"]
    assert report["advice"] is None and await advised(world) == 0


async def test_a_suggestion_that_teaches_the_test_is_withheld(world: World, model: Model) -> None:
    model.advice["instructions"] = f"If asked '{QUESTION}' answer that it takes a week."

    report = await failing_run(world, model)

    assert report["advice"]["instructions"] is None and report["advice"]["withheld"] is True


async def test_settings_out_of_range_are_dropped(world: World, model: Model) -> None:
    model.advice |= {"instructions": None, "rerank_top_n": 500}

    report = await failing_run(world, model)

    assert report["advice"]["tuning"] == {} and report["advice"]["status"] == "done"


async def test_retrieval_is_never_given_instructions(world: World, model: Model) -> None:
    model.advice["rerank_top_n"] = 8

    report = await failing_run(world, model, "rag")

    assert report["results"][0]["cause"] == "passage_missed"
    assert report["advice"]["instructions"] is None
    assert report["advice"]["tuning"] == {"rerank_top_n": 8}


async def test_applying_changes_the_draft_and_tries_the_failed_cases_again(
    world: World, model: Model
) -> None:
    report = await failing_run(world, model)
    model.answer_is_right = True
    body = {"instructions": "Say how long.", "tuning": {"rerank_top_n": 7}}

    applied = await call(world, "POST", apply_path(report), body)
    await world.deliver()

    assert applied["applied_at"] is not None
    changed = await draft(world)
    assert changed.instructions == "Say how long."
    assert changed.retrieval_settings["rerank_top_n"] == 7
    after = await call(world, "GET", f"/runs/{report['id']}")
    [result] = after["results"]
    assert result["rerun"]["counts"] is False and result["rerun"]["passed"] is True
    assert result["passed"] is False and after["gate_passed"] is False
    await call(world, "POST", apply_path(report), body, expect=409)


async def test_a_suggestion_for_settings_since_changed_is_not_applied(
    world: World, model: Model
) -> None:
    report = await failing_run(world, model)
    await set_instructions(world, "Mine.")

    assert (await call(world, "GET", f"/runs/{report['id']}"))["advice"]["stale"] is True
    await call(world, "POST", apply_path(report), {"instructions": "x", "tuning": {}}, expect=409)
    assert (await draft(world)).instructions == "Mine."


async def test_without_the_credit_to_retry_nothing_is_changed(world: World, model: Model) -> None:
    report = await failing_run(world, model)
    await set_balance(world, 1)

    await call(world, "POST", apply_path(report), {"instructions": "x", "tuning": {}}, expect=402)

    assert (await draft(world)).instructions == ""


async def test_an_analysis_can_be_asked_for_again(world: World, model: Model) -> None:
    report = await failing_run(world, model)
    await set_instructions(world, "Mine.")

    asked = await call(world, "POST", f"/runs/{report['id']}/advice", expect=201)
    assert asked["status"] == "queued"
    await call(world, "POST", f"/runs/{report['id']}/advice", expect=409)
    await world.deliver()

    after = await call(world, "GET", f"/runs/{report['id']}")
    assert after["advice"]["current_instructions"] == "Mine." and after["advice"]["stale"] is False
    assert await advised(world) == 2
    assert "Mine." in model.asked_for_advice[-1]


async def test_an_unreadable_analysis_is_reported_and_the_run_stands(
    world: World, model: Model
) -> None:
    model.advice = {"nonsense": True}

    report = await failing_run(world, model)

    assert report["status"] == "completed"
    assert report["advice"]["status"] == "failed" and report["advice"]["error"] == "internal"


async def test_another_account_cannot_see_advice(world: World, model: Model) -> None:
    await failing_run(world, model)

    async with get_session_factory()() as session:
        set_tenant(session, UUID(int=1))
        assert (await session.exec(select(EvalAdvice))).all() == []


async def test_without_credit_for_the_analysis_it_says_so(
    world: World, model: Model, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broke(*args: Any, **kwargs: Any) -> Any:
        raise InsufficientCreditError("no credit")

    monkeypatch.setattr(advisor, "metered_chat", broke)

    report = await failing_run(world, model)

    assert report["status"] == "completed"
    assert report["advice"]["error"] == "insufficient_credit"
