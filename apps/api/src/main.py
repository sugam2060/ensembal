"""Application entry point: builds the FastAPI app (NestJS: main.ts)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app_module import register_modules
from core.config import get_settings
from core.errors import AppError
from core.limits import BodyLimit
from core.logs import RequestLog, setup_logging
from core.tracing import flush_traces
from database.db_engine import dispose_engine
from llm.metered import drain
from widget.stream import drain as drain_replies


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Again: `fastapi run` imports the app first and configures logging after.
    setup_logging()
    yield
    await drain_replies()  # before the model calls they are made of
    await drain()
    flush_traces()
    await dispose_engine()


async def handle_app_error(request: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, AppError)
    return JSONResponse({"detail": str(error)}, status_code=error.status_code)


def create_app() -> FastAPI:
    setup_logging()
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        lifespan=lifespan,
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.docs_enabled else None,
    )
    app.add_middleware(BodyLimit)
    app.add_middleware(RequestLog)
    app.add_exception_handler(AppError, handle_app_error)
    register_modules(app)
    return app


app = create_app()
