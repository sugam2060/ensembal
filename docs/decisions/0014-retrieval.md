# 0014: Hybrid retrieval with reranking

## Context

Documents are chunked and embedded. The support agent needs the passages that
answer a question, and evaluation runs need to measure that step on its own.

## Choice

- Two searches over our own `chunks` table: exact cosine distance in pgvector, and
  Postgres full-text search for any of the question's words.
- LangChain orchestrates them: two `BaseRetriever`s in an `EnsembleRetriever`
  (reciprocal rank fusion, c = 60, equal weights), wrapped in a
  `ContextualCompressionRetriever` that reranks with Voyage `rerank-3`.
- The draft's settings decide the sizes: each search finds `retrieval_top_k`, the
  best `retrieval_top_k` after fusion are reranked, `rerank_top_n` are kept.
- Searched: the newest ready version of each live document. A version that is
  processing or failed leaves the previous one in use.
- Both paid calls (query embedding, rerank) are held and settled. Voyage is called
  over plain HTTP because the reply's token count is what we charge.
- A reranker failure is an error. Falling back to unranked results would change
  answer quality without anyone seeing it, including in evaluation runs.

## Why

The search stays in the database that enforces tenant isolation and versions.
Keywords catch names and codes that embeddings blur; embeddings catch wording that
keywords miss; a reranker reads question and passage together.

## Rejected

- LangChain's `PGVector` store: makes its own tables, outside row-level security.
- `langchain-voyageai`: does not report the tokens billed.
- `plainto_tsquery` as it is (every word required): misses most questions.
- A score cut-off: whether to refuse is the agent's decision, and no evaluation yet
  says where a cut-off would be.

## Limits

The embedding is charged even if the rerank that follows cannot be afforded or
fails: a rerank's size is known only after searching. The loss is a fraction of a
hundredth of a credit.

Full-text search is configured for English. Passages and questions go to Voyage.
Quality is unmeasured until the retrieval evaluations (part 1.4).

## Rate limits

A 429 from Voyage is asked again, under the same hold, since a refusal is not billed. A
waiting person gets short waits (2 and 5 seconds); eval runs wait up to 90 seconds, long
enough for a per-minute limit to pass. The status code of a failure is logged.
