import asyncio
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import httpx
import pytest

from core import keep_awake
from core.config import Settings

pytestmark = pytest.mark.anyio

KATHMANDU = ZoneInfo("Asia/Kathmandu")  # UTC+05:45


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def at(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 1, 1, hour, minute, tzinfo=UTC)


def test_the_window_is_read_in_its_own_timezone() -> None:
    hours = keep_awake.parse_hours("08:00-19:00")

    # 02:15 UTC is 08:00 in Kathmandu, and 13:15 UTC is 19:00.
    assert keep_awake.is_inside(at(2, 15), hours, KATHMANDU)
    assert not keep_awake.is_inside(at(2, 14), hours, KATHMANDU)
    assert keep_awake.is_inside(at(13, 14), hours, KATHMANDU)
    assert not keep_awake.is_inside(at(13, 15), hours, KATHMANDU)


def test_a_window_can_run_over_midnight() -> None:
    hours = keep_awake.parse_hours("22:00-02:00")

    assert keep_awake.is_inside(at(23), hours, ZoneInfo("UTC"))
    assert keep_awake.is_inside(at(1), hours, ZoneInfo("UTC"))
    assert not keep_awake.is_inside(at(12), hours, ZoneInfo("UTC"))


@pytest.mark.parametrize(
    "setting",
    [{"keep_awake_hours": "8 to 7"}, {"keep_awake_timezone": "Mars/Olympus"}],
)
def test_a_bad_window_stops_the_start_up(setting: dict[str, str]) -> None:
    with pytest.raises(ValueError):
        Settings.model_validate({"keep_awake_urls": "https://a.test/health", **setting})


async def test_one_address_failing_does_not_stop_the_others_or_the_next_round(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[str] = []
    two_rounds = asyncio.Event()

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(str(request.url))
        if len(asked) == 4:
            two_rounds.set()
        if request.url.host == "down.test":
            raise httpx.ConnectError("refused")
        return httpx.Response(200)

    monkeypatch.setattr(keep_awake, "INTERVAL_SECONDS", 0)
    client = httpx.AsyncClient(transport=httpx.MockTransport(answer))
    task = asyncio.create_task(
        keep_awake.run(
            ["https://down.test/health", "https://up.test/health"],
            keep_awake.parse_hours("00:00-00:00"),  # the same start and end: all day
            ZoneInfo("UTC"),
            client,
        )
    )
    await asyncio.wait_for(two_rounds.wait(), timeout=5)
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)

    assert asked[:4] == ["https://down.test/health", "https://up.test/health"] * 2
