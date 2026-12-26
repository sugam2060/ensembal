from fastapi import APIRouter, status

from auth.dependencies import ManagerAccess, OwnerAccess
from members.dependencies import ManagedWorkspace, MemberServiceDep
from members.schemas import Member, RoleChange, WorkspaceGrant, WorkspaceMember

router = APIRouter(prefix="/v1/tenants/{tenant_id}", tags=["members"])


@router.get("/members")
async def list_members(access: ManagerAccess, service: MemberServiceDep) -> list[Member]:
    return await service.list_all(access)


@router.patch("/members/{user_id}")
async def change_role(
    user_id: str, data: RoleChange, access: OwnerAccess, service: MemberServiceDep
) -> Member:
    return await service.change_role(access, user_id, data.role)


@router.delete("/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(user_id: str, access: ManagerAccess, service: MemberServiceDep) -> None:
    await service.remove(access, user_id)


@router.get("/assistants/{assistant_id}/members")
async def list_workspace_members(
    access: ManagedWorkspace, service: MemberServiceDep
) -> list[WorkspaceMember]:
    return await service.list_workspace(access)


@router.put("/assistants/{assistant_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def set_workspace_role(
    user_id: str, data: WorkspaceGrant, access: ManagedWorkspace, service: MemberServiceDep
) -> None:
    await service.set_workspace_role(access, user_id, data.role)


@router.delete(
    "/assistants/{assistant_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def remove_workspace_role(
    user_id: str, access: ManagedWorkspace, service: MemberServiceDep
) -> None:
    await service.remove_workspace_role(access, user_id)
