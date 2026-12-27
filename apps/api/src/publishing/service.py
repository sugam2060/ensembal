"""Publishing moves one pointer to a version whose evals have been run."""

import logging
from typing import Any
from uuid import UUID

from sqlmodel.ext.asyncio.session import AsyncSession

from catalogue.service import CatalogueService
from core.errors import ConflictError, NotFoundError, ServiceUnavailableError
from evals.readiness import readiness
from ingestion.service import hold_documents
from publishing.schemas import Check, PublishStatus, VersionInfo
from retrieval.service import live_version_ids
from widget.admin import WidgetAdminService
from widget.page import chat_page, page_config
from workspaces import service as workspaces

logger = logging.getLogger(__name__)


class PublishingService:
    async def status(self, session: AsyncSession, assistant_id: UUID) -> PublishStatus:
        assistant, draft = await workspaces.assistant_and_draft(session, assistant_id)
        documents = await live_version_ids(session, assistant_id)
        checks = [
            Check(suite=c.suite, problems=c.problems, warnings=c.warnings)
            for c in await readiness(session, draft, documents)
        ]
        versions = [
            VersionInfo(
                id=v.id,
                number=v.number,
                model=v.model,
                published_at=v.frozen_at,
                is_live=v.id == assistant.published_version_id,
            )
            for v in await workspaces.frozen_versions(session, assistant_id)
            if v.id is not None and v.frozen_at is not None
        ]
        return PublishStatus(
            ready=not any(c.problems for c in checks),
            checks=checks,
            live=next((v for v in versions if v.is_live), None),
            versions=versions,
        )

    async def publish(self, session: AsyncSession, assistant_id: UUID) -> PublishStatus:
        # Documents first, then the assistant: the order deleting a document takes them in.
        await hold_documents(session, assistant_id)
        _, draft = await workspaces.assistant_and_draft(session, assistant_id, hold=True)
        documents = await live_version_ids(session, assistant_id)
        checks = await readiness(session, draft, documents)
        problems = [f"{c.suite}: {p}" for c in checks for p in c.problems]
        if problems:
            raise ConflictError("not ready to publish. " + "; ".join(problems))
        await CatalogueService().require_active(session, draft.model)
        await workspaces.publish_draft(session, assistant_id, documents)
        await WidgetAdminService().ensure_key(session, draft.tenant_id, assistant_id)
        await session.flush()
        config = await page_config(session, assistant_id)
        status = await self._committed(session, assistant_id)
        await _store_page(assistant_id, config)
        return status

    async def restore(
        self, session: AsyncSession, assistant_id: UUID, version_id: UUID
    ) -> PublishStatus:
        """Back to an earlier version, whose evals were run when it was first published."""
        frozen = {v.id: v for v in await workspaces.frozen_versions(session, assistant_id)}
        if version_id not in frozen:
            raise NotFoundError("published version not found")
        await CatalogueService().require_active(session, frozen[version_id].model)
        await workspaces.set_published(session, assistant_id, version_id)
        return await self._committed(session, assistant_id)

    async def unpublish(self, session: AsyncSession, assistant_id: UUID) -> PublishStatus:
        await workspaces.set_published(session, assistant_id, None)
        return await self._committed(session, assistant_id)

    async def _committed(self, session: AsyncSession, assistant_id: UUID) -> PublishStatus:
        # Read before committing: the tenant is set for this transaction only.
        await session.flush()
        status = await self.status(session, assistant_id)
        await session.commit()
        return status


async def _store_page(assistant_id: UUID, config: dict[str, Any]) -> None:
    """The visitor's page, ready before the first visit. It is made on a visit if not."""
    try:
        await chat_page(assistant_id, config)
    except ServiceUnavailableError as error:  # the widget is not built here
        logger.warning("chat page not stored: %s", error)
