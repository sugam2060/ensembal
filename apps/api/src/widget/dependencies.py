from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from assistant.service import AgentService
from core.errors import UnauthorizedError
from database.db_engine import get_session_factory
from retrieval.service import RetrievalService
from widget.admin import WidgetAdminService
from widget.service import Visitor, WidgetService

bearer = HTTPBearer(auto_error=False)


def widget_service() -> WidgetService:
    sessions = get_session_factory()
    return WidgetService(sessions, AgentService(sessions, RetrievalService(sessions)))


WidgetServiceDep = Annotated[WidgetService, Depends(widget_service)]


async def current_visitor(
    key: str,
    service: WidgetServiceDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Visitor:
    """The widget's permission: a session token for the assistant the key names."""
    if credentials is None:
        raise UnauthorizedError("the session has expired")
    return await service.authenticate(key, credentials.credentials)


VisitorDep = Annotated[Visitor, Depends(current_visitor)]


def client_ip(request: Request) -> str:
    # Behind a proxy, uvicorn's --proxy-headers must name it as trusted.
    return request.client.host if request.client else ""


ClientIp = Annotated[str, Depends(client_ip)]


def widget_admin_service() -> WidgetAdminService:
    return WidgetAdminService()


WidgetAdminDep = Annotated[WidgetAdminService, Depends(widget_admin_service)]
