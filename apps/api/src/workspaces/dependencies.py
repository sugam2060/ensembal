from typing import Annotated

from fastapi import Depends

from catalogue.dependencies import get_catalogue_service
from core.config import get_settings
from workspaces.service import WorkspaceService


def get_workspace_service() -> WorkspaceService:
    return WorkspaceService(get_settings().answer_model, get_catalogue_service())


WorkspaceServiceDep = Annotated[WorkspaceService, Depends(get_workspace_service)]
