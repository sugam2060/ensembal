from fastapi import APIRouter, status

from auth.dependencies import EditorAccess, ManagerAccess, MemberAccess, ViewerAccess
from workspaces.dependencies import WorkspaceServiceDep
from workspaces.schemas import (
    WorkspaceCreate,
    WorkspaceDetail,
    WorkspaceSummary,
    WorkspaceUpdate,
)

router = APIRouter(prefix="/v1/tenants/{tenant_id}/assistants", tags=["workspaces"])


@router.get("")
async def list_workspaces(
    access: MemberAccess, service: WorkspaceServiceDep
) -> list[WorkspaceSummary]:
    return await service.list_visible(access)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_workspace(
    data: WorkspaceCreate, access: ManagerAccess, service: WorkspaceServiceDep
) -> WorkspaceDetail:
    return await service.create(access, data)


@router.get("/{assistant_id}")
async def get_workspace(access: ViewerAccess, service: WorkspaceServiceDep) -> WorkspaceDetail:
    return await service.get(access)


@router.put("/{assistant_id}")
async def update_workspace(
    data: WorkspaceUpdate, access: EditorAccess, service: WorkspaceServiceDep
) -> WorkspaceDetail:
    return await service.update(access, data)
