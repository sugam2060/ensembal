# 0011: Chunking, embeddings and where vectors live

## Context

A parsed document has to become passages that can be searched, and be updated without paying
for all of it again.

## Choice

- Vectors stay in **Postgres with pgvector**, in the `chunks` table. Search is exact for now.
- A chunk stays inside one section and starts with its heading path. Tables (split by rows,
  header repeated) and figures are chunks of their own.
- Figures are described by `claude-haiku-5-5` and the description is embedded with the text.
  Without an Anthropic key they keep their captions only.
- Embeddings are OpenAI `text-embedding-3-small`, held and settled like every model call.
- Each chunk stores a hash of its exact text. An unchanged hash under the same model copies the
  old vector, so editing one section pays for that section only.
- A file that was parsed but failed to index is requeued as the same version. Parsing is read
  from disk, not paid for again.
  A parse job that was sent but not collected (lost connection, timeout) is collected on the
  next upload, not sent again. Embedding batches already paid for are kept beside the file.
- How a new version reuses pages and removes old chunks: `0013-document-updates.md`.
- Chunk size and "describe figures" are settings of the assistant's draft, applied when a
  document is next processed.

## Why

Vectors, permissions and versions change in one transaction, and row-level security already
separates tenants. A separate store would need that separation built a second time.

## Rejected

- **Qdrant, Pinecone, Weaviate:** another service holding tenant data, excluded from version 1.
  Qdrant is the candidate at millions of chunks.
- **HNSW now:** approximate search loses results under tenant filters; add it when exact search
  is measurably slow.
- **Fixed-size sliding windows:** one edit shifts every later chunk, so all would be embedded
  again.
