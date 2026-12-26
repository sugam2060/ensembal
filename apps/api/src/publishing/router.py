"""Viewers see what is live and what is missing. Editors change what visitors get."""

from uuid import UUID

from fastapi import APIRouter

from auth.dependencies import EditorAccess, ViewerAccess
from publishing.dependencies import PublishingServiceDep
from publishing.schemas import PublishStatus

router = APIRouter(
    prefix="/v1/tenants/{tenant_id}/assistants/{assistant_id}/publishing", tags=["publishing"]
)


@router.get("")
async def publish_status(access: ViewerAccess, service: PublishingServiceDep) -> PublishStatus:
    return await service.status(access.session, access.assistant_id)


@router.post("")
async def publish(access: EditorAccess, service: PublishingServiceDep) -> PublishStatus:
    return await service.publish(access.session, access.assistant_id)


@router.post("/versions/{version_id}")
async def restore_version(
    version_id: UUID, access: EditorAccess, service: PublishingServiceDep
) -> PublishStatus:
    return await service.restore(access.session, access.assistant_id, version_id)


@router.delete("")
async def unpublish(access: EditorAccess, service: PublishingServiceDep) -> PublishStatus:
    return await service.unpublish(access.session, access.assistant_id)
