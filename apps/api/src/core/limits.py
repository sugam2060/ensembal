"""The largest request body. The framework reads an upload before it checks who sent it."""

from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

MAX_BODY_BYTES = 21 * 1024 * 1024  # the largest upload and the form around it
TOO_LARGE = "the request is too large"
WIDGET_BODY_BYTES = 16 * 1024


class BodyLimit:
    def __init__(self, app: ASGIApp, limit: int = MAX_BODY_BYTES) -> None:
        self.app = app
        self.limit = limit

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        # Public routes take a short message, nothing like an upload.
        limit = WIDGET_BODY_BYTES if scope["path"].startswith("/v1/widget/") else self.limit
        declared = dict(scope["headers"]).get(b"content-length", b"")
        if declared.isdigit() and int(declared) > limit:
            await JSONResponse({"detail": TOO_LARGE}, status_code=413)(scope, receive, send)
            return
        read = 0

        async def counted() -> Message:  # for a body that does not declare its length
            nonlocal read
            message = await receive()
            read += len(message.get("body", b""))
            if read > limit:
                raise HTTPException(413, TOO_LARGE)
            return message

        await self.app(scope, counted, send)
