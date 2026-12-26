from fastapi import APIRouter

from auth.dependencies import MemberAccess, ViewerAccess
from workspaces.dependencies import WorkspaceServiceDep
from workspaces.schemas import WorkspaceSummary

router = APIRouter(prefix="/v1/tenants/{tenant_id}/assistants", tags=["workspaces"])


@router.get("")
async def list_workspaces(
    access: MemberAccess, service: WorkspaceServiceDep
) -> list[WorkspaceSummary]:
    return await service.list_visible(access)


@router.get("/{assistant_id}")
async def get_workspace(access: ViewerAccess, service: WorkspaceServiceDep) -> WorkspaceSummary:
    return await service.get(access)
