from uuid import UUID

from sqlmodel.ext.asyncio.session import AsyncSession

from core.config import get_settings
from database.db_engine import set_tenant
from retrieval.service import RetrievalService, SearchResult
from workspaces.service import draft_tuning


class SearchService:
    def __init__(self, retrieval: RetrievalService) -> None:
        self.retrieval = retrieval

    async def search(
        self,
        tenant_id: UUID,
        assistant_id: UUID,
        question: str,
        *,
        top_k: int | None = None,
        top_n: int | None = None,
    ) -> SearchResult:
        """With the draft's settings. The overrides are for comparing them."""
        async with self.retrieval.sessions() as session:
            set_tenant(session, tenant_id)
            tuning = await draft_tuning(session, assistant_id)
        keep = top_n or tuning.rerank_top_n
        return await self.retrieval.search(
            tenant_id,
            assistant_id,
            question,
            top_k=max(top_k or tuning.retrieval_top_k, keep),
            top_n=keep,
        )

    async def release(self, session: AsyncSession) -> None:
        """End the request's transaction: none may stay open while a model runs."""
        await session.commit()

    @staticmethod
    def credit_nanos() -> int:
        return get_settings().credit_nanos
