"""What the business sets up for its widget, and the questions visitors left."""

import secrets
import string
from uuid import UUID

from sqlmodel.ext.asyncio.session import AsyncSession

from billing.service import CreditService
from core.config import get_settings
from core.errors import NotFoundError
from database.schema import AllowedOrigin, PublishableKey, Ticket
from widget import repository
from widget.schemas import TicketInfo, WidgetSettings

LETTERS = string.ascii_letters + string.digits


class WidgetAdminService:
    async def settings(self, session: AsyncSession, assistant_id: UUID) -> WidgetSettings:
        config = get_settings()
        key = await repository.active_key(session, assistant_id)
        limit, spent = await CreditService().widget_limit(session, assistant_id)
        tag = f'<script src="{config.public_url}/loader.js" data-key="{key}" async></script>'
        return WidgetSettings(
            key=key,
            script_tag=tag if key else None,
            origins=await repository.origins(session, assistant_id),
            daily_limit_credits=None if limit is None else limit / config.credit_nanos,
            spent_today_credits=spent / config.credit_nanos,
        )

    async def set_origins(
        self, session: AsyncSession, tenant_id: UUID, assistant_id: UUID, origins: list[str]
    ) -> WidgetSettings:
        await repository.clear_origins(session, assistant_id)
        session.add_all(
            AllowedOrigin(tenant_id=tenant_id, assistant_id=assistant_id, origin=origin)
            for origin in origins
        )
        return await self._committed(session, assistant_id)

    async def set_limit(
        self, session: AsyncSession, assistant_id: UUID, credits: int | None
    ) -> WidgetSettings:
        nanos = None if credits is None else credits * get_settings().credit_nanos
        await CreditService().set_widget_limit(session, assistant_id, nanos)
        return await self._committed(session, assistant_id)

    async def new_key(
        self, session: AsyncSession, tenant_id: UUID, assistant_id: UUID
    ) -> WidgetSettings:
        """The old one stops working at once."""
        await repository.revoke_keys(session, assistant_id)
        self._add_key(session, tenant_id, assistant_id)
        return await self._committed(session, assistant_id)

    async def ensure_key(self, session: AsyncSession, tenant_id: UUID, assistant_id: UUID) -> None:
        """For publishing, which commits."""
        if await repository.active_key(session, assistant_id) is None:
            self._add_key(session, tenant_id, assistant_id)

    async def revoke_key(self, session: AsyncSession, assistant_id: UUID) -> WidgetSettings:
        await repository.revoke_keys(session, assistant_id)
        return await self._committed(session, assistant_id)

    async def tickets(self, session: AsyncSession, assistant_id: UUID) -> list[TicketInfo]:
        return [self._ticket(t) for t in await repository.tickets(session, assistant_id)]

    async def set_ticket(
        self, session: AsyncSession, assistant_id: UUID, ticket_id: UUID, status: str
    ) -> TicketInfo:
        ticket = await repository.ticket(session, assistant_id, ticket_id)
        if ticket is None:
            raise NotFoundError("ticket not found")
        ticket.status = status
        await session.flush()
        info = self._ticket(ticket)
        await session.commit()
        return info

    def _add_key(self, session: AsyncSession, tenant_id: UUID, assistant_id: UUID) -> None:
        key = "pk_live_" + "".join(secrets.choice(LETTERS) for _ in range(32))
        session.add(PublishableKey(tenant_id=tenant_id, assistant_id=assistant_id, key=key))

    async def _committed(self, session: AsyncSession, assistant_id: UUID) -> WidgetSettings:
        # Read before committing: the tenant is set for this transaction only.
        await session.flush()
        settings = await self.settings(session, assistant_id)
        await session.commit()
        return settings

    def _ticket(self, ticket: Ticket) -> TicketInfo:
        return TicketInfo.model_validate(ticket, from_attributes=True)
