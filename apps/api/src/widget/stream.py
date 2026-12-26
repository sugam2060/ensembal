"""Replies being written: they finish whether or not anyone is still reading.

The wire format is server-sent events. Lines starting with ":" only keep it open.
"""

import asyncio
import json
import logging
from collections import Counter
from collections.abc import AsyncIterator, Coroutine
from typing import Any
from uuid import UUID

logger = logging.getLogger(__name__)

HEARTBEAT_SECONDS = 15  # proxies close a silent connection
DRAIN_SECONDS = 150

# (name, data), then None. Only text, citation, cannot_answer, error and done.
Events = asyncio.Queue[tuple[str, dict[str, Any]] | None]

_running: set[asyncio.Task[None]] = set()
_slots: Counter[UUID] = Counter()  # replies being written, for each assistant


def _finished(task: asyncio.Task[None]) -> None:
    _running.discard(task)
    if not task.cancelled() and (error := task.exception()) is not None:
        logger.error("reply failed: %s", type(error).__name__)  # never its message


def reserve(assistant_id: UUID, most: int, most_each: int) -> bool:
    """Take a place before anything is awaited, or a burst would all be let in."""
    if _slots.total() >= most or _slots[assistant_id] >= most_each:
        return False
    _slots[assistant_id] += 1
    return True


def free(assistant_id: UUID) -> None:
    _slots[assistant_id] -= 1
    if _slots[assistant_id] <= 0:
        del _slots[assistant_id]


def start(reply: Coroutine[Any, Any, None], assistant_id: UUID) -> None:
    """The place reserved for it is freed when it ends."""
    task = asyncio.create_task(reply)
    _running.add(task)
    task.add_done_callback(_finished)
    task.add_done_callback(lambda _: free(assistant_id))


def running() -> int:
    return _slots.total()


async def drain() -> None:
    """On shutdown, and in tests: let replies be written and saved."""
    if _running:
        await asyncio.wait(set(_running), timeout=DRAIN_SECONDS)


async def frames(events: Events) -> AsyncIterator[str]:
    while True:
        try:
            event = await asyncio.wait_for(events.get(), HEARTBEAT_SECONDS)
        except TimeoutError:
            yield ": ping\n\n"
            continue
        if event is None:
            return
        name, data = event
        yield f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
