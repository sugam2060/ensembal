"""Business logic. No HTTP concerns here (NestJS: provider)."""

import logging

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel.ext.asyncio.session import AsyncSession

from health.schemas import HealthStatus

logger = logging.getLogger(__name__)


class HealthService:
    def check(self) -> HealthStatus:
        return HealthStatus(status="ok")

    async def database_reachable(self, session: AsyncSession) -> bool:
        try:
            await (await session.connection()).execute(text("SELECT 1"))
        except (SQLAlchemyError, OSError):
            logger.warning("database readiness check failed", exc_info=True)
            return False
        return True
