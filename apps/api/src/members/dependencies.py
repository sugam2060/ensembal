from typing import Annotated

from fastapi import Depends

from auth.dependencies import ViewerAccess, require_manager
from auth.schemas import WorkspaceAccess
from members.service import MemberService


def get_member_service() -> MemberService:
    return MemberService()


MemberServiceDep = Annotated[MemberService, Depends(get_member_service)]


def require_workspace_manager(access: ViewerAccess) -> WorkspaceAccess:
    require_manager(access)
    return access


ManagedWorkspace = Annotated[WorkspaceAccess, Depends(require_workspace_manager)]
