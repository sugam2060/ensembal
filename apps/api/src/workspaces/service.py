from auth.schemas import MANAGERS, Access, WorkspaceAccess
from core.errors import NotFoundError
from database.schema import Assistant
from workspaces.repository import all_workspaces, assigned_workspaces
from workspaces.schemas import WorkspaceSummary


class WorkspaceService:
    async def list_visible(self, access: Access) -> list[WorkspaceSummary]:
        if access.role in MANAGERS:
            return [
                WorkspaceSummary(id=a.id, name=a.name, can_edit=True)
                for a in await all_workspaces(access.session)
            ]
        rows = await assigned_workspaces(access.session, access.user.id)
        return [
            WorkspaceSummary(id=a.id, name=a.name, can_edit=role == "editor") for a, role in rows
        ]

    async def get(self, access: WorkspaceAccess) -> WorkspaceSummary:
        assistant = await access.session.get(Assistant, access.assistant_id)
        if assistant is None:
            raise NotFoundError("workspace not found")
        return WorkspaceSummary(id=assistant.id, name=assistant.name, can_edit=access.can_edit)
