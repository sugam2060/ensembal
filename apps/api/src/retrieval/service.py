"""Hybrid search with reranking: what the support agent will use as its tool."""

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from langchain_classic.retrievers import ContextualCompressionRetriever, EnsembleRetriever
from sqlmodel.ext.asyncio.session import AsyncSession

from billing import ledger
from core import tracing
from core.config import get_settings
from database.db_engine import set_tenant
from llm.factory import metered_embedder, metered_reranker, require_search_keys
from llm.rerank import QUICK
from retrieval import repository
from retrieval.rerank import Reranker
from retrieval.retrievers import KeywordRetriever, VectorRetriever


@dataclass(frozen=True)
class Passage:
    chunk_id: UUID
    title: str
    page: int | None
    heading: str | None
    kind: str
    content: str
    image_key: str | None
    vector_rank: int | None  # 1 is best; None means that search did not find it
    keyword_rank: int | None
    score: float  # the reranker's


@dataclass(frozen=True)
class SearchResult:
    passages: list[Passage]
    cost_nanos: int


@dataclass(frozen=True)
class Sample:
    document_id: UUID
    kind: str
    content: str


async def live_version_ids(session: AsyncSession, assistant_id: UUID) -> list[UUID]:
    """The document versions a search would read now."""
    return list((await session.exec(repository.live_versions(assistant_id))).all())


async def live_document_ids(session: AsyncSession, assistant_id: UUID) -> set[UUID]:
    return set(await repository.live_documents(session, assistant_id))


class RetrievalService:
    def __init__(self, sessions: ledger.Sessions, *, rank_waits: Sequence[int] = QUICK) -> None:
        self.sessions = sessions
        self.rank_waits = rank_waits  # how long to sit out the reranker's rate limit

    async def search(
        self,
        tenant_id: UUID,
        assistant_id: UUID,
        question: str,
        *,
        top_k: int,
        top_n: int,
        version_id: UUID | None = None,
        document_versions: Sequence[UUID] | None = None,
        from_widget: bool = False,
    ) -> SearchResult:
        """Find the passages of this assistant's documents that best answer the question.

        Each side finds top_k; fused, the best top_k are reranked down to top_n.
        A published version's id searches what it froze, an eval run its `document_versions`;
        without either, the newest documents.
        """
        async with self.sessions() as session:
            set_tenant(session, tenant_id)
            versions = (
                repository.published_versions(assistant_id, version_id)
                if version_id
                else repository.listed_versions(assistant_id, document_versions)
                if document_versions is not None
                else repository.live_versions(assistant_id)
            )
            searchable = await repository.any_version(session, versions)
        if not searchable:
            return SearchResult([], 0)  # nothing to search, so nothing to pay for

        require_search_keys()
        payer = ledger.Payer(tenant_id, assistant_id)
        embedder = await metered_embedder(self.sessions, payer, from_widget=from_widget)
        reranker = await metered_reranker(
            self.sessions, payer, waits=self.rank_waits, from_widget=from_widget
        )
        scope = {
            "sessions": self.sessions,
            "tenant_id": tenant_id,
            "versions": versions,
            "model": get_settings().embedding_model,
            "limit": top_k,
        }
        by_meaning = VectorRetriever(embedder=embedder, **scope)
        by_words = KeywordRetriever(**scope)
        retriever = ContextualCompressionRetriever(
            base_retriever=EnsembleRetriever(
                retrievers=[by_meaning, by_words], weights=[0.5, 0.5], id_key="chunk_id"
            ),
            base_compressor=Reranker(reranker=reranker, candidates=top_k, keep=top_n),
        )
        documents = await retriever.ainvoke(question)

        meaning = {chunk: rank for rank, chunk in enumerate(by_meaning.found, start=1)}
        words = {chunk: rank for rank, chunk in enumerate(by_words.found, start=1)}
        passages = []
        for document in documents:
            chunk_id = UUID(document.metadata["chunk_id"])
            passages.append(
                Passage(
                    chunk_id=chunk_id,
                    title=document.metadata["title"],
                    page=document.metadata["page"],
                    heading=document.metadata["heading"],
                    kind=document.metadata["kind"],
                    content=document.page_content,
                    image_key=document.metadata["image_key"],
                    vector_rank=meaning.get(chunk_id),
                    keyword_rank=words.get(chunk_id),
                    score=document.metadata["score"],
                )
            )
        _trace(payer, passages)
        return SearchResult(passages, embedder.spent_nanos + reranker.spent_nanos)

    async def sample(self, tenant_id: UUID, assistant_id: UUID, *, limit: int) -> list[Sample]:
        """Passages at random, to write test questions from. Costs nothing."""
        async with self.sessions() as session:
            set_tenant(session, tenant_id)
            versions = repository.live_versions(assistant_id)
            rows = await repository.sample(session, versions, limit)
        return [Sample(*row) for row in rows]


def _trace(payer: ledger.Payer, passages: list[Passage]) -> None:
    """Which chunks came back and how they scored. Never their text or the question."""
    with tracing.never_fail():
        if not (tracer := tracing.get_tracer()):
            return
        tracer.start_observation(
            name="retrieval",
            metadata={
                "tenant_id": str(payer.tenant_id),
                "assistant_id": str(payer.assistant_id),
                "chunks": [{"id": str(p.chunk_id), "score": p.score} for p in passages],
            },
        ).end()


async def documents_of(session: AsyncSession, chunk_ids: Sequence[UUID]) -> dict[UUID, UUID]:
    """The document each of these chunks belongs to; a chunk since removed is left out."""
    return await repository.documents_of(session, chunk_ids)


async def passage_texts(session: AsyncSession, chunk_ids: Sequence[UUID]) -> dict[UUID, str]:
    """What each of these chunks says; a chunk since removed is left out."""
    return await repository.texts_of(session, chunk_ids)
