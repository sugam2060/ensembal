"""JSON logs, one object per line, tagged with the request they belong to.

Log lines carry ids and outcomes. An error is named by type and place, never by its
message, which can repeat what a visitor or a document said.
"""

import json
import logging
import re
import sys
import time
import traceback
from contextvars import ContextVar
from datetime import UTC, datetime
from uuid import uuid4

from starlette.types import ASGIApp, Message, Receive, Scope, Send

request_id: ContextVar[str | None] = ContextVar("request_id", default=None)
ACCEPTED_ID = re.compile(r"[A-Za-z0-9-]{1,64}")

access = logging.getLogger("access")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        line = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if current := request_id.get():
            line["request_id"] = current
        if record.exc_info and record.exc_info[0]:
            kind, _, trace = record.exc_info
            line["error"] = kind.__name__
            line["at"] = " < ".join(
                f"{frame.filename}:{frame.lineno}"
                for frame in reversed(traceback.extract_tb(trace)[-8:])
            )
        return json.dumps(line, ensure_ascii=False)


def setup_logging() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(logging.INFO)
    # The server's own loggers go through ours. Its access log prints raw paths.
    for name in ("uvicorn", "uvicorn.error", "fastapi_cli"):
        server = logging.getLogger(name)
        server.handlers, server.propagate = [], True
    logging.getLogger("uvicorn.access").disabled = True
    # httpx logs every full URL, and a download link carries its own access key.
    logging.getLogger("httpx").setLevel(logging.WARNING)


class RequestLog:
    """Gives each request an id and logs one line when it ends."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        given = dict(scope["headers"]).get(b"x-request-id", b"").decode("latin-1")
        current = given if ACCEPTED_ID.fullmatch(given) else uuid4().hex
        token = request_id.set(current)
        status, started = 500, time.perf_counter()

        async def tagged(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message["headers"] = [*message["headers"], (b"x-request-id", current.encode())]
            await send(message)

        try:
            await self.app(scope, receive, tagged)
        finally:
            # The route's template, not the path: a path can hold a secret or an id.
            route = getattr(scope.get("route"), "path", "unmatched")
            took = (time.perf_counter() - started) * 1000
            access.info("%s %s %s %.0fms", scope["method"], route, status, took)
            request_id.reset(token)
