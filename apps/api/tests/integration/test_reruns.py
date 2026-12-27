"""Running one case of a run again: what fills the run, and what is only a trial."""

from typing import Any
from uuid import UUID

import pytest
from langchain_core.messages import AIMessage, BaseMessage
from tests.integration.api_helpers import World
from tests.integration.credit_helpers import CREDIT
from tests.integration.test_evals import (
    Model,
    call,
    case,
    document,
    model,
    run,
    world,
)
from tests.integration.test_retrieval import NEAR, add_document, holds

from billing.service import CreditService
from database.db_engine import get_session_factory, set_tenant
from database.schema import AssistantVersion
from workspaces.service import draft_version_id

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("database")]

__all__ = ["model", "world"]  # fixtures


async def set_instructions(world: World, instructions: str) -> None:
    async with get_session_factory()() as session:
        set_tenant(session, world.tenant_id)
        version_id = await draft_version_id(session, world.first)
        draft = await session.get(AssistantVersion, version_id)
        assert draft is not None
        draft.instructions = instructions
        await session.commit()


async def set_balance(world: World, nanos: int) -> None:
    async with get_session_factory()() as session:
        set_tenant(session, world.tenant_id)
        service = CreditService()
        have = await service.available(session, world.first)
        await service.allocate(session, world.tenant_id, world.first, nanos - have, "test")


def rerun_path(report: Any, case_id: str) -> str:
    return f"/runs/{report['id']}/cases/{case_id}/rerun"


async def rerun(world: World, report: Any, case_id: str) -> Any:
    """Ask for it, let the worker do it, and read the run again."""
    asked = await call(world, "POST", rerun_path(report, case_id), expect=201)
    assert asked["status"] == "queued"
    await world.deliver()
    return await call(world, "GET", f"/runs/{report['id']}")


def answers(used: list[tuple[str, str]]) -> int:
    return sum(purpose == "answer" for purpose, _ in used)


async def failed_case(world: World, model: Model) -> Any:
    """A completed run with one case that failed."""
    await document(world)
    model.answer_is_right = False
    await call(world, "POST", "/cases", case("Refunds?"), expect=201)
    return await run(world, "agent")


async def stopped_run(world: World, questions: int = 1) -> Any:
    """A run that ran out of credit before any case."""
    await document(world)
    for i in range(questions):
        await call(world, "POST", "/cases", case(f"Refunds {i}?"), expect=201)
    started = await call(world, "POST", "/runs", {"suite": "agent"}, expect=201)
    await set_balance(world, 0)
    await world.deliver()
    await set_balance(world, 500 * CREDIT)
    stopped = await call(world, "GET", f"/runs/{started['id']}")
    assert stopped["error"] == "insufficient_credit" and stopped["results"] == []
    return stopped


async def test_a_failed_case_is_tried_with_the_new_settings_and_never_counts(
    world: World, model: Model
) -> None:
    report = await failed_case(world, model)
    [result] = report["results"]
    assert result["rerunnable"] == "trial"
    await set_instructions(world, "Be exact.")
    model.answer_is_right = True

    after = await rerun(world, report, result["case_id"])

    [now] = after["results"]
    assert now["passed"] is False and after["pass_count"] == 0  # the run is as it was
    assert after["cost_nanos"] == report["cost_nanos"] and after["gate_passed"] is False
    assert now["rerun"]["counts"] is False and now["rerun"]["status"] == "done"
    assert now["rerun"]["passed"] is True and now["rerun"]["cost_nanos"] > 0
    assert answers(await holds(world.tenant_id)) == 4  # two calls each, held and settled


async def test_a_retry_with_the_same_settings_does_not_replace_a_fail(
    world: World, model: Model
) -> None:
    report = await failed_case(world, model)
    model.answer_is_right = True

    after = await rerun(world, report, report["results"][0]["case_id"])

    [now] = after["results"]
    assert now["passed"] is False and now["rerun"]["passed"] is True
    assert now["rerun"]["counts"] is False


async def test_cases_that_never_ran_fill_the_run_one_at_a_time(world: World, model: Model) -> None:
    stopped = await stopped_run(world, questions=2)
    first, second = stopped["not_run"]
    assert first["rerunnable"] == "counts" and first["question"] == "Refunds 0?"

    halfway = await rerun(world, stopped, first["case_id"])

    assert halfway["status"] == "failed" and halfway["done"] == 1
    assert [n["case_id"] for n in halfway["not_run"]] == [second["case_id"]]
    assert halfway["results"][0]["rerun"]["counts"] is True
    assert answers(await holds(world.tenant_id)) == 2  # one to search, one to answer

    done = await rerun(world, stopped, second["case_id"])

    assert done["status"] == "completed" and done["not_run"] == []
    assert done["pass_count"] == 2 and done["gate_passed"] is False  # two are too few
    assert "needs 20" in done["gate_reasons"][0]


async def test_a_case_that_errored_fills_the_run(
    world: World, model: Model, monkeypatch: pytest.MonkeyPatch
) -> None:
    await document(world)
    await call(world, "POST", "/cases", case("Refunds?"), expect=201)
    spoken = model.ainvoke

    async def down(messages: list[BaseMessage]) -> AIMessage:
        raise TimeoutError

    monkeypatch.setattr(model, "ainvoke", down)
    report = await run(world, "agent")
    [result] = report["results"]
    assert result["outcome"] == "error" and result["rerunnable"] == "counts"
    monkeypatch.setattr(model, "ainvoke", spoken)

    after = await rerun(world, report, result["case_id"])

    assert after["status"] == "completed" and after["results"][0]["passed"] is True


async def test_a_case_that_never_ran_is_only_a_trial_once_settings_change(
    world: World, model: Model
) -> None:
    stopped = await stopped_run(world)
    await set_instructions(world, "Be exact.")
    current = await call(world, "GET", f"/runs/{stopped['id']}")
    [waiting] = current["not_run"]
    assert waiting["rerunnable"] == "trial"

    after = await rerun(world, stopped, waiting["case_id"])

    assert after["status"] == "failed" and after["done"] == 0 and after["results"] == []
    assert after["not_run"][0]["rerun"]["passed"] is True


async def test_only_failed_or_unrun_cases_can_be_run_again(world: World, model: Model) -> None:
    await document(world)
    await call(world, "POST", "/cases", case("Refunds?"), expect=201)
    report = await run(world, "agent")
    [result] = report["results"]
    assert result["passed"] is True and result["rerunnable"] is None

    await call(world, "POST", rerun_path(report, result["case_id"]), expect=409)


async def test_one_case_at_a_time_and_not_while_the_run_goes(world: World, model: Model) -> None:
    stopped = await stopped_run(world, questions=2)
    first, second = stopped["not_run"]

    await call(world, "POST", rerun_path(stopped, first["case_id"]), expect=201)

    waiting = await call(world, "GET", f"/runs/{stopped['id']}")
    assert waiting["rerunning"] is True
    assert [n["rerunnable"] for n in waiting["not_run"]] == [None, None]
    await call(world, "POST", rerun_path(stopped, second["case_id"]), expect=409)
    await call(world, "POST", f"/runs/{stopped['id']}/resume", expect=409)


async def test_a_case_cannot_be_run_again_without_the_credit_for_it(
    world: World, model: Model
) -> None:
    report = await failed_case(world, model)
    await set_balance(world, 1)

    await call(world, "POST", rerun_path(report, report["results"][0]["case_id"]), expect=402)


async def test_a_case_edited_while_it_waits_does_not_fill_the_run(
    world: World, model: Model
) -> None:
    stopped = await stopped_run(world)
    case_id = stopped["not_run"][0]["case_id"]
    await call(world, "POST", rerun_path(stopped, case_id), expect=201)
    await call(world, "PUT", f"/cases/{case_id}", case("An easier one?"))

    await world.deliver()

    after = await call(world, "GET", f"/runs/{stopped['id']}")
    assert after["results"] == [] and after["not_run"][0]["rerun"]["status"] == "failed"
    assert after["not_run"][0]["rerun"]["error"] == "changed"
    assert after["not_run"][0]["rerunnable"] == "trial"


async def test_documents_added_after_the_run_make_it_a_trial(world: World, model: Model) -> None:
    stopped = await stopped_run(world)
    await add_document(world.tenant_id, world.first, "new.pdf", ("ready", [("x", NEAR)]))

    current = await call(world, "GET", f"/runs/{stopped['id']}")

    assert current["not_run"][0]["rerunnable"] == "trial"


async def test_another_account_cannot_see_a_rerun(world: World, model: Model) -> None:
    from sqlmodel import select

    from database.schema import EvalRerun

    report = await failed_case(world, model)
    await rerun(world, report, report["results"][0]["case_id"])

    async with get_session_factory()() as session:
        set_tenant(session, UUID(int=1))
        assert (await session.exec(select(EvalRerun))).all() == []


async def test_a_rerun_the_provider_cannot_answer_says_so(
    world: World, model: Model, monkeypatch: pytest.MonkeyPatch
) -> None:
    report = await failed_case(world, model)

    async def down(messages: list[BaseMessage]) -> AIMessage:
        raise TimeoutError

    monkeypatch.setattr(model, "ainvoke", down)

    after = await rerun(world, report, report["results"][0]["case_id"])

    trial = after["results"][0]["rerun"]
    assert trial["status"] == "done" and trial["outcome"] == "error"
    assert after["results"][0]["rerunnable"] == "trial"
