from typing import cast

from auth.schemas import MANAGERS, Access, WorkspaceAccess
from catalogue.service import CatalogueService
from core.errors import NotFoundError
from database.schema import Assistant, AssistantVersion
from workspaces.repository import all_workspaces, assigned_workspaces, draft_of
from workspaces.schemas import (
    Draft,
    Position,
    Theme,
    Tuning,
    WorkspaceCreate,
    WorkspaceDetail,
    WorkspaceSummary,
)


def detail(
    assistant: Assistant, version: AssistantVersion | None, *, can_edit: bool
) -> WorkspaceDetail:
    draft = version and Draft(
        number=version.number,
        instructions=version.instructions,
        model=version.model,
        tuning=Tuning.model_validate(version.retrieval_settings),
    )
    return WorkspaceDetail(
        id=assistant.id,
        name=assistant.name,
        can_edit=can_edit,
        greeting=assistant.greeting or "",
        position=cast(Position, assistant.position or "right"),
        theme=Theme.model_validate(assistant.theme or {}),
        draft=draft,
    )


class WorkspaceService:
    def __init__(self, answer_model: str, catalogue: CatalogueService) -> None:
        self.answer_model = answer_model
        self.catalogue = catalogue

    async def create(self, access: Access, data: WorkspaceCreate) -> WorkspaceDetail:
        """A workspace starts with one draft. Nothing is published until it passes evals."""
        session = access.session
        model = data.model or self.answer_model
        await self.catalogue.require_active(session, model)
        assistant = Assistant(
            tenant_id=access.tenant_id,
            name=data.name,
            greeting=data.greeting,
            position=data.position,
            theme=data.theme.model_dump(),
        )
        session.add(assistant)
        await session.flush()
        version = AssistantVersion(
            tenant_id=access.tenant_id,
            assistant_id=assistant.id,
            number=1,
            instructions=data.instructions,
            model=model,
            retrieval_settings=data.tuning.model_dump(),
        )
        session.add(version)
        # Read what we need before the commit expires the objects.
        created = detail(assistant, version, can_edit=True)
        await session.commit()
        return created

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

    async def get(self, access: WorkspaceAccess) -> WorkspaceDetail:
        assistant = await access.session.get(Assistant, access.assistant_id)
        if assistant is None:
            raise NotFoundError("assistant not found")
        draft = await draft_of(access.session, access.assistant_id)
        return detail(assistant, draft, can_edit=access.can_edit)
