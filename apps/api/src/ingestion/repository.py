from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import Row, func, text
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel import col, delete, select
from sqlmodel.ext.asyncio.session import AsyncSession

from database.schema import Chunk, Document, DocumentVersion
from ingestion.schemas import ParseError

Sessions = async_sessionmaker[AsyncSession]


async def document_named(session: AsyncSession, assistant_id: UUID, title: str) -> Document | None:
    query = select(Document).where(
        col(Document.assistant_id) == assistant_id,
        col(Document.title) == title,
        col(Document.deleted_at).is_(None),
    )
    return (await session.exec(query.with_for_update())).first()


async def document_of(
    session: AsyncSession, assistant_id: UUID, document_id: UUID
) -> Document | None:
    """Locked, like `document_named`, so two uploads cannot take one version number."""
    query = select(Document).where(
        col(Document.id) == document_id,
        col(Document.assistant_id) == assistant_id,
        col(Document.deleted_at).is_(None),
    )
    return (await session.exec(query.with_for_update())).first()


async def earlier_versions(
    session: AsyncSession, document_id: UUID, number: int
) -> list[tuple[int, str]]:
    """The older versions and where their files are, newest first."""
    query = (
        select(DocumentVersion.number, DocumentVersion.storage_key)
        .where(
            col(DocumentVersion.document_id) == document_id,
            col(DocumentVersion.number) < number,
        )
        .order_by(col(DocumentVersion.number).desc())
    )
    return [(older, key) for older, key in (await session.exec(query)).all() if key]


async def versions_of_document(
    session: AsyncSession, document_id: UUID
) -> Sequence[DocumentVersion]:
    query = select(DocumentVersion).where(col(DocumentVersion.document_id) == document_id)
    return (await session.exec(query)).all()


async def delete_chunks(session: AsyncSession, document_id: UUID) -> None:
    """Of every version, frozen ones too: a deleted document is no longer answered from."""
    versions = select(DocumentVersion.id).where(col(DocumentVersion.document_id) == document_id)
    await session.exec(delete(Chunk).where(col(Chunk.document_version_id).in_(versions)))


async def lock_document_of(session: AsyncSession, version_id: UUID) -> Document | None:
    """Hold the document: taken before its versions are changed, as `delete` does."""
    query = (
        select(Document)
        .join(DocumentVersion, col(DocumentVersion.document_id) == col(Document.id))
        .where(col(DocumentVersion.id) == version_id)
        .with_for_update(of=Document)
    )
    return (await session.exec(query)).first()


async def ensure_live(session: AsyncSession, version_id: UUID) -> None:
    """Stop work on a deleted document. Holds it, so what follows cannot be deleted unseen."""
    document = await lock_document_of(session, version_id)
    if document is None or document.deleted_at is not None:
        raise ParseError("deleted")


async def delete_superseded(session: AsyncSession, document_id: UUID) -> None:
    """The chunks of versions older than the newest ready one.

    A frozen assistant version keeps the ones it was evaluated on.
    """
    connection = await session.connection()
    # One at a time for a document, so two finishing together see each other.
    await connection.execute(
        text("SELECT 1 FROM documents WHERE id = :document FOR UPDATE"),
        {"document": document_id},
    )
    await connection.execute(
        text(
            "DELETE FROM chunks c USING document_versions v "
            "WHERE c.document_version_id = v.id AND v.document_id = :document "
            "AND v.number < (SELECT max(number) FROM document_versions "
            "WHERE document_id = :document AND status = 'ready') "
            "AND NOT EXISTS (SELECT 1 FROM assistant_version_documents l "
            "JOIN assistant_versions a ON a.id = l.assistant_version_id "
            "WHERE l.document_version_id = v.id AND a.status = 'frozen')"
        ),
        {"document": document_id},
    )


async def latest_version(session: AsyncSession, document_id: UUID) -> DocumentVersion | None:
    query = (
        select(DocumentVersion)
        .where(col(DocumentVersion.document_id) == document_id)
        .order_by(col(DocumentVersion.number).desc())
        .limit(1)
    )
    return (await session.exec(query)).first()


async def queue_parsing(session: AsyncSession, tenant_id: UUID, version_id: UUID) -> None:
    """The job exists exactly when the caller's transaction commits."""
    connection = await session.connection()
    await connection.execute(
        text("SELECT queue_ingestion(:tenant, :version)"),
        {"tenant": tenant_id, "version": version_id},
    )


async def versions_of(
    session: AsyncSession, assistant_id: UUID
) -> Sequence[Row[tuple[object, ...]]]:
    connection = await session.connection()
    result = await connection.execute(
        text(
            "SELECT d.title, v.number, v.status, v.page_count, v.error_code "
            "FROM document_versions v JOIN documents d ON d.id = v.document_id "
            "WHERE v.assistant_id = :assistant AND d.deleted_at IS NULL "
            "ORDER BY d.title, v.number"
        ),
        {"assistant": assistant_id},
    )
    return result.all()


async def has_chunks(session: AsyncSession, version_id: UUID) -> bool:
    query = select(Chunk.id).where(col(Chunk.document_version_id) == version_id).limit(1)
    return (await session.exec(query)).first() is not None


async def known_vectors(
    session: AsyncSession, assistant_id: UUID, model: str, hashes: Sequence[bytes]
) -> dict[bytes, Any]:
    """Vectors this assistant already paid for, by the hash of the text."""
    query = (
        select(Chunk.content_hash, Chunk.embedding)
        .join(DocumentVersion, col(DocumentVersion.id) == col(Chunk.document_version_id))
        .where(
            col(DocumentVersion.assistant_id) == assistant_id,
            col(Chunk.embedding_model) == model,
            col(Chunk.content_hash).in_(hashes),
        )
    )
    return {digest: vector for digest, vector in (await session.exec(query)).all()}


async def replace_chunks(
    session: AsyncSession, version_id: UUID, model: str, chunks: Sequence[Chunk]
) -> None:
    await session.exec(
        delete(Chunk).where(
            col(Chunk.document_version_id) == version_id, col(Chunk.embedding_model) == model
        )
    )
    session.add_all(chunks)


async def documents_of(
    session: AsyncSession, assistant_id: UUID
) -> Sequence[tuple[Document, DocumentVersion, int]]:
    """Each live document with its latest version and that version's chunk count."""
    latest = (
        select(col(DocumentVersion.document_id), func.max(DocumentVersion.number).label("number"))
        .where(col(DocumentVersion.assistant_id) == assistant_id)
        .group_by(col(DocumentVersion.document_id))
        .subquery()
    )
    chunks = (
        select(func.count())
        .where(col(Chunk.document_version_id) == col(DocumentVersion.id))
        .scalar_subquery()
    )
    query = (
        select(Document, DocumentVersion, chunks)
        .join(latest, latest.c.document_id == col(Document.id))
        .join(
            DocumentVersion,
            (col(DocumentVersion.document_id) == col(Document.id))
            & (col(DocumentVersion.number) == latest.c.number),
        )
        .where(col(Document.assistant_id) == assistant_id, col(Document.deleted_at).is_(None))
        .order_by(col(Document.title))
    )
    return (await session.exec(query)).all()


async def chunks_of(
    session: AsyncSession, assistant_id: UUID, document_id: UUID, offset: int, limit: int
) -> tuple[int, Sequence[Chunk]]:
    """Of the latest version of one document of this assistant."""
    version = (
        select(DocumentVersion.id)
        .where(
            col(DocumentVersion.assistant_id) == assistant_id,
            col(DocumentVersion.document_id) == document_id,
        )
        .order_by(col(DocumentVersion.number).desc())
        .limit(1)
        .scalar_subquery()
    )
    matching = col(Chunk.document_version_id) == version
    total = (await session.exec(select(func.count()).select_from(Chunk).where(matching))).one()
    query = select(Chunk).where(matching).order_by(col(Chunk.ordinal)).offset(offset).limit(limit)
    return total, (await session.exec(query)).all()


async def lock_documents(session: AsyncSession, assistant_id: UUID) -> None:
    query = (
        select(Document.id)
        .where(col(Document.assistant_id) == assistant_id)
        .order_by(col(Document.id))  # one order, so two holders cannot block each other
        .with_for_update(key_share=True)  # rows that only refer to a document may still be added
    )
    await session.exec(query)
