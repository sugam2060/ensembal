"""Reranking as a LangChain document compressor."""

from collections.abc import Sequence

from langchain_core.callbacks import Callbacks
from langchain_core.documents import BaseDocumentCompressor, Document
from pydantic import ConfigDict

from llm.rerank import MeteredReranker


class Reranker(BaseDocumentCompressor):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    reranker: MeteredReranker
    candidates: int  # how many of the fused results are worth paying to rank
    keep: int

    def compress_documents(
        self, documents: Sequence[Document], query: str, callbacks: Callbacks = None
    ) -> Sequence[Document]:
        raise NotImplementedError("async only")

    async def acompress_documents(
        self, documents: Sequence[Document], query: str, callbacks: Callbacks = None
    ) -> Sequence[Document]:
        best = list(documents[: self.candidates])
        if not best:
            return []
        ranked = await self.reranker.rerank(query, [d.page_content for d in best])
        for index, score in ranked:
            best[index].metadata["score"] = score
        return [best[index] for index, _ in ranked[: self.keep]]
