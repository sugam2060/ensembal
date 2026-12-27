"""Requests our own public addresses, so a host that sleeps when idle stays up.

For Render's free tier (docs/decisions/0020-deployment.md). It cannot wake a service that is
already asleep, so something outside has to make the first request of the window.
"""

import asyncio
import logging
from datetime import UTC, datetime, time, tzinfo

import httpx

logger = logging.getLogger(__name__)

# Render sleeps a service after 15 minutes without a request.
INTERVAL_SECONDS = 600.0

Hours = tuple[time, time]


def parse_hours(value: str) -> Hours:
    """ "08:00-19:00". The same start and end mean all day."""
    start, separator, end = value.partition("-")
    if not separator:
        raise ValueError("hours must look like 08:00-19:00")
    return time.fromisoformat(start.strip()), time.fromisoformat(end.strip())


def is_inside(now: datetime, hours: Hours, zone: tzinfo) -> bool:
    start, end = hours
    local = now.astimezone(zone).time()
    if start < end:
        return start <= local < end
    return local >= start or local < end  # over midnight, or all day


async def run(urls: list[str], hours: Hours, zone: tzinfo, client: httpx.AsyncClient) -> None:
    async with client:
        while True:
            if is_inside(datetime.now(UTC), hours, zone):
                for url in urls:
                    try:
                        await client.get(url)
                    except httpx.HTTPError:
                        logger.warning("keep-awake request failed", exc_info=True)
            await asyncio.sleep(INTERVAL_SECONDS)
