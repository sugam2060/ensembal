"""The two searches as LangChain retrievers.

Each opens its own short session, because they run at the same time, and remembers
the order it found things in.
"""

from typing import Any
from uuid import UUID

from langchain_core.callbacks import (
    AsyncCallbackManagerForRetrieverRun,
    CallbackManagerForRetrieverRun,
)
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from pydantic import Field

from billing import ledger
from database.db_engine import set_tenant
from llm.embeddings import MeteredEmbedder
from retrieval import repository
from retrieval.repository import Found


class ChunkRetriever(BaseRetriever):
    sessions: ledger.Sessions
    tenant_id: UUID
    versions: Any  # a subquery of document version ids
    model: str
    limit: int
    found: list[UUID] = Field(default_factory=list)  # chunk ids, best first

    def _get_relevant_documents(
        self, query: str, *, run_manager: CallbackManagerForRetrieverRun
    ) -> list[Document]:
        raise NotImplementedError("async only")

    def _documents(self, rows: list[Found]) -> list[Document]:
        self.found = [row.chunk_id for row in rows]
        return [
            Document(
                page_content=row.content,
                metadata={
                    "chunk_id": str(row.chunk_id),
                    "title": row.title,
                    "page": row.page,
                    "heading": row.heading,
                    "kind": row.kind,
                    "image_key": row.image_key,
                },
            )
            for row in rows
        ]


class VectorRetriever(ChunkRetriever):
    embedder: MeteredEmbedder

    async def _aget_relevant_documents(
        self, query: str, *, run_manager: AsyncCallbackManagerForRetrieverRun
    ) -> list[Document]:
        [vector] = await self.embedder.embed([query])  # before the session: never held open
        async with self.sessions() as session:
            set_tenant(session, self.tenant_id)
            rows = await repository.nearest(session, self.versions, self.model, vector, self.limit)
        return self._documents(rows)


class KeywordRetriever(ChunkRetriever):
    async def _aget_relevant_documents(
        self, query: str, *, run_manager: AsyncCallbackManagerForRetrieverRun
    ) -> list[Document]:
        async with self.sessions() as session:
            set_tenant(session, self.tenant_id)
            rows = await repository.matching(session, self.versions, self.model, query, self.limit)
        return self._documents(rows)
