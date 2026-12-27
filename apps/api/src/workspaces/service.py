from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import cast
from uuid import UUID

from sqlmodel.ext.asyncio.session import AsyncSession

from auth.schemas import MANAGERS, Access, WorkspaceAccess
from catalogue.service import CatalogueService
from core.errors import ConflictError, NotFoundError
from database.schema import Assistant, AssistantVersion, AssistantVersionDocument
from workspaces import repository
from workspaces.repository import all_workspaces, assigned_workspaces, assistant_of, draft_of
from workspaces.schemas import (
    AnswerTuning,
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


async def change_draft(
    session: AsyncSession, assistant_id: UUID, instructions: str, tuning: AnswerTuning
) -> None:
    """For a suggested fix: instructions and answer settings only, and the caller commits."""
    _, draft = await assistant_and_draft(session, assistant_id, hold=True)
    draft.instructions = instructions
    draft.retrieval_settings = draft.retrieval_settings | tuning.model_dump()
    await session.flush()


async def assistant_and_draft(
    session: AsyncSession, assistant_id: UUID, *, hold: bool = False
) -> tuple[Assistant, AssistantVersion]:
    assistant = await assistant_of(session, assistant_id, hold=hold)
    if assistant is None:
        raise NotFoundError("assistant not found")
    draft = await draft_of(session, assistant_id)
    if draft is None:
        raise ConflictError("this assistant has no draft")
    return assistant, draft


async def publish_draft(
    session: AsyncSession, assistant_id: UUID, document_version_ids: Sequence[UUID]
) -> None:
    """Freeze the draft with these documents, make it live and open the next draft.

    The caller has checked the gate and holds the assistant; the caller commits.
    """
    assistant, draft = await assistant_and_draft(session, assistant_id, hold=True)
    assert draft.id is not None
    # Linked while still a draft: a frozen version's links cannot change.
    session.add_all(
        AssistantVersionDocument(
            tenant_id=assistant.tenant_id,
            assistant_id=assistant_id,
            assistant_version_id=draft.id,
            document_version_id=document,
        )
        for document in document_version_ids
    )
    await session.flush()
    following = AssistantVersion(
        tenant_id=assistant.tenant_id,
        assistant_id=assistant_id,
        number=draft.number + 1,
        instructions=draft.instructions,
        model=draft.model,
        retrieval_settings=dict(draft.retrieval_settings),
    )
    draft.status = "frozen"
    draft.frozen_at = datetime.now(UTC)
    await session.flush()  # before the new draft: there may be only one
    session.add(following)
    assistant.published_version_id = draft.id
    await session.flush()


async def set_published(session: AsyncSession, assistant_id: UUID, version_id: UUID | None) -> None:
    assistant = await assistant_of(session, assistant_id, hold=True)
    if assistant is None:
        raise NotFoundError("assistant not found")
    assistant.published_version_id = version_id
    await session.flush()


async def frozen_versions(session: AsyncSession, assistant_id: UUID) -> Sequence[AssistantVersion]:
    return await repository.frozen_versions(session, assistant_id)


@dataclass(frozen=True)
class WidgetLook:
    """What a visitor sees. Not versioned: a change shows at once."""

    name: str
    greeting: str
    position: Position
    theme: Theme


async def widget_look(session: AsyncSession, assistant_id: UUID) -> WidgetLook:
    assistant = await assistant_of(session, assistant_id)
    if assistant is None:
        raise NotFoundError("assistant not found")
    return WidgetLook(
        name=assistant.name,
        greeting=assistant.greeting or "Hi, how can I help?",
        position=cast(Position, assistant.position),
        theme=Theme.model_validate(assistant.theme or {}),
    )


async def published_settings(
    session: AsyncSession, assistant_id: UUID
) -> tuple[UUID, Draft] | None:
    """The live version's id and how it answers; None if nothing is published."""
    assistant = await assistant_of(session, assistant_id)
    if assistant is None or assistant.published_version_id is None:
        return None
    version = await session.get(AssistantVersion, assistant.published_version_id)
    if version is None or version.id is None:
        return None
    settings = Draft(
        number=version.number,
        instructions=version.instructions,
        model=version.model,
        tuning=Tuning.model_validate(version.retrieval_settings),
    )
    return version.id, settings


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
        assistant = await assistant_of(session, access.assistant_id, hold=True)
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
