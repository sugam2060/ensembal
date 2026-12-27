"""The two searches, over our own tables so row-level security and versions apply."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, cast
from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy import Float, Text, bindparam, func
from sqlalchemy import cast as sql_cast
from sqlalchemy.dialects.postgresql import TSQUERY, distinct_on
from sqlalchemy.orm import defer
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from database.schema import AssistantVersionDocument, Chunk, Document, DocumentVersion


@dataclass(frozen=True)
class Found:
    chunk_id: UUID
    title: str
    page: int | None
    heading: str | None
    kind: str
    content: str
    image_key: str | None


def live_versions(assistant_id: UUID) -> Any:
    """The newest ready version of each of the assistant's documents, as a subquery.

    Each search reads it in the same statement as the chunks, so a document replaced
    while the question was being embedded is found in its new form, not lost.
    A published assistant version searches `published_versions` instead.
    """
    return (
        select(col(DocumentVersion.id))
        .join(Document, col(Document.id) == col(DocumentVersion.document_id))
        .where(
            col(Document.assistant_id) == assistant_id,
            col(Document.deleted_at).is_(None),
            col(DocumentVersion.status) == "ready",
            col(DocumentVersion.content_deleted_at).is_(None),
        )
        .order_by(col(DocumentVersion.document_id), col(DocumentVersion.number).desc())
        .ext(distinct_on(col(DocumentVersion.document_id)))
    )


def published_versions(assistant_id: UUID, version_id: UUID) -> Any:
    """The document versions a published assistant version froze, less what was deleted."""
    return (
        select(col(DocumentVersion.id))
        .join(Document, col(Document.id) == col(DocumentVersion.document_id))
        .join(
            AssistantVersionDocument,
            col(AssistantVersionDocument.document_version_id) == col(DocumentVersion.id),
        )
        .where(
            col(AssistantVersionDocument.assistant_id) == assistant_id,
            col(AssistantVersionDocument.assistant_version_id) == version_id,
            col(Document.deleted_at).is_(None),
            col(DocumentVersion.content_deleted_at).is_(None),
        )
    )


def listed_versions(assistant_id: UUID, version_ids: Sequence[UUID]) -> Any:
    """These document versions and no newer ones, less what was deleted."""
    return (
        select(col(DocumentVersion.id))
        .join(Document, col(Document.id) == col(DocumentVersion.document_id))
        .where(
            col(Document.assistant_id) == assistant_id,
            col(DocumentVersion.id).in_(version_ids),
            col(Document.deleted_at).is_(None),
            col(DocumentVersion.content_deleted_at).is_(None),
        )
    )


async def any_version(session: AsyncSession, versions: Any) -> bool:
    return (await session.exec(versions.limit(1))).first() is not None


async def _chunks(
    session: AsyncSession,
    versions: Any,
    model: str,
    order: Sequence[Any],
    limit: int,
    *where: Any,
) -> list[Found]:
    query = (
        select(Chunk, col(Document.title))
        # The vector is large and not needed once the database has ordered by it.
        .options(defer(cast(Any, Chunk.embedding)))
        .join(DocumentVersion, col(DocumentVersion.id) == col(Chunk.document_version_id))
        .join(Document, col(Document.id) == col(DocumentVersion.document_id))
        .where(
            col(Chunk.document_version_id).in_(versions),
            col(Chunk.embedding_model) == model,
            *where,
        )
        .order_by(*order, col(Chunk.id))
        .limit(limit)
    )
    return [
        Found(
            chunk_id=chunk.id,
            title=title,
            page=chunk.page,
            heading=chunk.heading,
            kind=chunk.kind,
            content=chunk.content,
            image_key=chunk.image_key,
        )
        for chunk, title in await session.exec(query)
    ]


async def nearest(
    session: AsyncSession,
    versions: Any,
    model: str,
    vector: list[float],
    limit: int,
) -> list[Found]:
    """Exact cosine search: no index yet, so nothing is missed."""
    distance = col(Chunk.embedding).op("<=>", return_type=Float)(
        bindparam("question", vector, type_=Vector())
    )
    return await _chunks(session, versions, model, [distance], limit)


async def matching(
    session: AsyncSession, versions: Any, model: str, question: str, limit: int
) -> list[Found]:
    """Full-text search for any of the question's words.

    plainto_tsquery reads the text as words only, never as operators; its ANDs
    become ORs, because a whole question rarely appears in one passage.
    """
    words = sql_cast(func.plainto_tsquery("english", question), Text)
    query = sql_cast(func.replace(words, "&", "|"), TSQUERY)
    search = cast(Any, col(Chunk.search))
    rank = func.ts_rank_cd(search, query).desc()
    return await _chunks(session, versions, model, [rank], limit, search.op("@@")(query))


async def sample(session: AsyncSession, versions: Any, limit: int) -> list[tuple[UUID, str, str]]:
    """Random (document, kind, content) from the live chunks, to write questions from."""
    query = (
        select(col(DocumentVersion.document_id), col(Chunk.kind), col(Chunk.content))
        .join(DocumentVersion, col(DocumentVersion.id) == col(Chunk.document_version_id))
        .where(col(Chunk.document_version_id).in_(versions))
        .order_by(func.random())
        .limit(limit)
    )
    return [(row[0], row[1], row[2]) for row in (await session.exec(query)).all()]


async def live_documents(session: AsyncSession, assistant_id: UUID) -> list[UUID]:
    query = select(col(Document.id)).where(
        col(Document.assistant_id) == assistant_id, col(Document.deleted_at).is_(None)
    )
    return [found for found in (await session.exec(query)).all() if found is not None]


async def documents_of(session: AsyncSession, chunk_ids: Sequence[UUID]) -> dict[UUID, UUID]:
    query = (
        select(col(Chunk.id), col(DocumentVersion.document_id))
        .join(DocumentVersion, col(DocumentVersion.id) == col(Chunk.document_version_id))
        .where(col(Chunk.id).in_(chunk_ids))
    )
    return {chunk: document for chunk, document in (await session.exec(query)).all()}


async def texts_of(session: AsyncSession, chunk_ids: Sequence[UUID]) -> dict[UUID, str]:
    query = select(col(Chunk.id), col(Chunk.content)).where(col(Chunk.id).in_(chunk_ids))
    return dict((await session.exec(query)).all())
