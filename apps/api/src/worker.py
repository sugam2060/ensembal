"""The background worker process: `uv run python src/worker.py`."""

import asyncio
import sys

from core.logs import setup_logging
from jobs import work

if __name__ == "__main__":
    setup_logging()
    # psycopg cannot use Windows' default event loop.
    loop = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    asyncio.run(work(), loop_factory=loop)
