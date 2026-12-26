"""Root module: the one place feature routers are plugged in (NestJS: app.module.ts)."""

from fastapi import FastAPI

from health.router import router as health_router


def register_modules(app: FastAPI) -> None:
    app.include_router(health_router)
