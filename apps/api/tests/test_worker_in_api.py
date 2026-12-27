"""The worker inside the API process, for hosts with no separate worker."""

import asyncio
from collections.abc import Iterator

import pytest

import jobs
from core.config import get_settings
from main import app, lifespan

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def events(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    seen: list[str] = []

    async def work(**options: object) -> None:
        seen.append("started")
        try:
            await asyncio.Event().wait()
        finally:
            seen.append("stopped")

    monkeypatch.setattr(jobs, "work", work)
    yield seen
    get_settings.cache_clear()


async def run_app() -> None:
    get_settings.cache_clear()
    async with lifespan(app):
        await asyncio.sleep(0.01)


async def test_the_worker_runs_while_the_api_does_when_asked_to(
    events: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RUN_WORKER_IN_API", "true")

    await run_app()

    assert events == ["started", "stopped"]


async def test_the_api_runs_no_worker_by_default(
    events: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RUN_WORKER_IN_API", "false")

    await run_app()

    assert events == []


async def test_a_worker_that_fails_is_started_again(monkeypatch: pytest.MonkeyPatch) -> None:
    attempts: list[int] = []
    third = asyncio.Event()

    async def work(**options: object) -> None:
        attempts.append(len(attempts))
        if len(attempts) < 3:
            raise OSError("database away")
        third.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(jobs, "work", work)
    monkeypatch.setattr(jobs, "RESTART_SECONDS", 0)

    task = asyncio.create_task(jobs.keep_working())
    await asyncio.wait_for(third.wait(), timeout=5)
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)

    assert attempts == [0, 1, 2]
