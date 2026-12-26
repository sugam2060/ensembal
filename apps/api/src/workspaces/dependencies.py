from typing import Annotated

from fastapi import Depends

from workspaces.service import WorkspaceService


def get_workspace_service() -> WorkspaceService:
    return WorkspaceService()


WorkspaceServiceDep = Annotated[WorkspaceService, Depends(get_workspace_service)]
