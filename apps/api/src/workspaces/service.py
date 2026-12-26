from typing import cast
from uuid import UUID

from sqlmodel.ext.asyncio.session import AsyncSession

from auth.schemas import MANAGERS, Access, WorkspaceAccess
from catalogue.service import CatalogueService
from core.errors import ConflictError, NotFoundError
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
    WorkspaceUpdate,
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


async def draft_tuning(session: AsyncSession, assistant_id: UUID) -> Tuning:
    """The settings that documents and answers follow."""
    draft = await draft_of(session, assistant_id)
    return Tuning.model_validate(draft.retrieval_settings) if draft else Tuning()


async def draft_settings(session: AsyncSession, assistant_id: UUID) -> Draft:
    """The draft's instructions, model and tuning: what testing it uses."""
    draft = await draft_of(session, assistant_id)
    if draft is None:
        raise ConflictError("this assistant has no draft")
    return Draft(
        number=draft.number,
        instructions=draft.instructions,
        model=draft.model,
        tuning=Tuning.model_validate(draft.retrieval_settings),
    )


async def draft_version_id(session: AsyncSession, assistant_id: UUID) -> UUID | None:
    draft = await draft_of(session, assistant_id)
    return draft.id if draft else None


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

    async def update(self, access: WorkspaceAccess, data: WorkspaceUpdate) -> WorkspaceDetail:
        """Changes the draft, never a frozen version: nothing live moves until evals pass."""
        session = access.session
        assistant = await session.get(Assistant, access.assistant_id)
        if assistant is None:
            raise NotFoundError("assistant not found")
        draft = await draft_of(session, access.assistant_id)
        if draft is None:
            raise ConflictError("this assistant has no draft to edit")
        if data.model != draft.model:  # one already chosen may since have been retired
            await self.catalogue.require_active(session, data.model)
        assistant.name = data.name
        assistant.greeting = data.greeting
        assistant.position = data.position
        assistant.theme = data.theme.model_dump()
        draft.instructions = data.instructions
        draft.model = data.model
        # What the request cannot name, the draft keeps.
        draft.retrieval_settings = draft.retrieval_settings | data.tuning.model_dump()
        updated = detail(assistant, draft, can_edit=True)
        await session.commit()
        return updated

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
