"""The widget's settings. Editors choose where it runs, managers what it may spend."""

from uuid import UUID

from fastapi import APIRouter

from auth.dependencies import EditorAccess, ManagerAccess, ViewerAccess
from widget.dependencies import WidgetAdminDep
from widget.schemas import (
    LimitIn,
    OriginsIn,
    TicketInfo,
    TicketStatusIn,
    WidgetSettings,
)

router = APIRouter(
    prefix="/v1/tenants/{tenant_id}/assistants/{assistant_id}/widget", tags=["widget settings"]
)


@router.get("")
async def widget_settings(access: ViewerAccess, service: WidgetAdminDep) -> WidgetSettings:
    return await service.settings(access.session, access.assistant_id)


@router.put("/origins")
async def set_origins(
    data: OriginsIn, access: EditorAccess, service: WidgetAdminDep
) -> WidgetSettings:
    return await service.set_origins(
        access.session, access.tenant_id, access.assistant_id, data.origins
    )


@router.put("/limit")
async def set_daily_limit(
    assistant_id: UUID, data: LimitIn, access: ManagerAccess, service: WidgetAdminDep
) -> WidgetSettings:
    return await service.set_limit(access.session, assistant_id, data.credits)


@router.post("/key")
async def new_key(access: EditorAccess, service: WidgetAdminDep) -> WidgetSettings:
    return await service.new_key(access.session, access.tenant_id, access.assistant_id)


@router.delete("/key")
async def revoke_key(access: EditorAccess, service: WidgetAdminDep) -> WidgetSettings:
    return await service.revoke_key(access.session, access.assistant_id)


@router.get("/tickets")
async def list_tickets(access: EditorAccess, service: WidgetAdminDep) -> list[TicketInfo]:
    """They hold people's email addresses, so not for viewers."""
    return await service.tickets(access.session, access.assistant_id)


@router.put("/tickets/{ticket_id}")
async def set_ticket(
    ticket_id: UUID, data: TicketStatusIn, access: EditorAccess, service: WidgetAdminDep
) -> TicketInfo:
    return await service.set_ticket(access.session, access.assistant_id, ticket_id, data.status)
