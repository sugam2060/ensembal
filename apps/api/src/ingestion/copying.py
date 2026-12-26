"""Moves an account's files from local disk into the store now configured.

Each file is copied under the readable key and the database is pointed at it. The local
file stays. Run it again after a failure: what has moved is left alone.
"""

import asyncio
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from sqlmodel import col, delete, select
from sqlmodel.ext.asyncio.session import AsyncSession

from core.storage import LocalStorage, Storage
from database.db_engine import set_tenant
from database.schema import Assistant, Chunk, Document, DocumentVersion, Tenant
from ingestion.keys import original_key, parsed_folder
from ingestion.repository import Sessions


@dataclass(frozen=True)
class Copied:
    title: str
    number: int
    outcome: str


async def copy_files(
    sessions: Sessions,
    tenant_id: UUID,
    source: LocalStorage,
    target: Storage,
    prefix: str,
) -> list[Copied]:
    async with sessions() as session:
        set_tenant(session, tenant_id)
        planned = await _planned(session, tenant_id, prefix)

    done: list[Copied] = []
    for title, number, status, version_id, old, new in planned:
        if status in ("pending", "processing"):  # the worker is writing under the old key
            done.append(Copied(title, number, "still processing, run again later"))
            continue
        files = await asyncio.to_thread(_local_files, source, old)
        if not files:
            done.append(Copied(title, number, "no local file, nothing to copy"))
            continue
        folder = str(Path(new).parent.as_posix())
        for name in files:
            key = f"{folder}/{name}"
            if not await asyncio.to_thread(target.exists, key):
                data = await asyncio.to_thread(source.get, f"{Path(old).parent.as_posix()}/{name}")
                await asyncio.to_thread(target.put, key, data)
        if new != old:  # only now that every file is there
            async with sessions() as session:
                set_tenant(session, tenant_id)
                await _point_at(session, version_id, old, new)
                await session.commit()
        done.append(Copied(title, number, f"copied to {new}"))
    return done


async def _planned(
    session: AsyncSession, tenant_id: UUID, prefix: str
) -> list[tuple[str, int, str, UUID, str, str]]:
    account = await session.get(Tenant, tenant_id)
    if account is None:
        return []
    query = (
        select(DocumentVersion, Document, Assistant)
        .join(Document, col(Document.id) == col(DocumentVersion.document_id))
        .join(Assistant, col(Assistant.id) == col(Document.assistant_id))
        .where(col(Document.deleted_at).is_(None))
        .order_by(col(Document.title), col(DocumentVersion.number))
    )
    planned = []
    for version, document, assistant in (await session.exec(query)).all():
        old = version.storage_key
        if old is None:
            continue
        assert version.id is not None and document.id is not None and assistant.id is not None
        new = old
        if not old.startswith(f"{prefix}/"):
            new = original_key(
                prefix,
                (account.name, tenant_id),
                (assistant.name, assistant.id),
                document.title,
                document.id,
                version.number,
            )
        planned.append(
            (document.title, version.number, version.status or "pending", version.id, old, new)
        )
    return planned


def _local_files(source: LocalStorage, original: str) -> list[str]:
    """Relative to the version's folder: the original and what parsing made of it."""
    folder = source.path(original).parent
    if not folder.is_dir():
        return []
    return sorted(
        path.relative_to(folder).as_posix()
        for path in folder.rglob("*")
        if path.is_file() and path.suffix != ".tmp"
    )


async def _point_at(session: AsyncSession, version_id: UUID, old: str, new: str) -> None:
    version = await session.get(DocumentVersion, version_id)
    assert version is not None
    version.storage_key = new
    # The app role may not edit chunks, so the ones with a figure are written again.
    query = select(Chunk).where(
        col(Chunk.document_version_id) == version_id, col(Chunk.image_key).is_not(None)
    )
    rows = (await session.exec(query)).all()
    again = [Chunk.model_validate(row.model_dump(exclude={"search"})) for row in rows]
    await session.exec(delete(Chunk).where(col(Chunk.id).in_([row.id for row in rows])))
    for chunk in again:
        assert chunk.image_key is not None
        chunk.image_key = chunk.image_key.replace(parsed_folder(old), parsed_folder(new), 1)
    session.add_all(again)
