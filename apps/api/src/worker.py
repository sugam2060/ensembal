"""The background worker process: `uv run python src/worker.py`."""

import asyncio
import sys

from core.logs import setup_logging
from jobs import open_worker


async def run() -> None:
    async with open_worker() as app:
        # Finished jobs are deleted; the outcome lives in email_messages.
        await app.run_worker_async(concurrency=5, delete_jobs="always")


if __name__ == "__main__":
    setup_logging()
    # psycopg cannot use Windows' default event loop.
    loop = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    asyncio.run(run(), loop_factory=loop)
