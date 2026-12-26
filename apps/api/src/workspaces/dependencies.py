from typing import Annotated

from fastapi import Depends

from core.config import get_settings
from workspaces.service import WorkspaceService


def get_workspace_service() -> WorkspaceService:
    return WorkspaceService(get_settings().answer_model)


WorkspaceServiceDep = Annotated[WorkspaceService, Depends(get_workspace_service)]
