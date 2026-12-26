"""Root module: the one place feature routers are plugged in (NestJS: app.module.ts)."""

from fastapi import FastAPI

from billing.router import router as billing_router
from catalogue.router import router as catalogue_router
from chat.router import router as chat_router
from documents.router import router as documents_router
from evaluations.router import router as evaluations_router
from health.router import router as health_router
from invitations.router import router as invitations_router
from members.router import router as members_router
from publishing.router import router as publishing_router
from search.router import router as search_router
from tenants.router import me_router
from tenants.router import router as tenants_router
from widget.admin_router import router as widget_admin_router
from widget.router import router as widget_router
from workspaces.router import router as workspaces_router


def register_modules(app: FastAPI) -> None:
    for router in (
        health_router,
        catalogue_router,
        billing_router,
        tenants_router,
        me_router,
        workspaces_router,
        documents_router,
        search_router,
        chat_router,
        evaluations_router,
        publishing_router,
        widget_router,
        widget_admin_router,
        members_router,
        invitations_router,
    ):
        app.include_router(router)
