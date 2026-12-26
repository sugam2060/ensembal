"""A parsed document into searchable chunks: describe figures, chunk, embed, store.

Run by the worker after parsing. No transaction is open while a model runs.
"""

import asyncio
import hashlib
import json
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from uuid import UUID

from core.errors import StorageUnavailableError
from core.storage import Storage
from database.db_engine import set_tenant
from database.schema import Chunk, DocumentVersion
from ingestion import repository
from ingestion.chunking import Piece, chunk_document
from ingestion.keys import parsed_folder
from ingestion.schemas import ParsedDocument, ParseError
from llm.embeddings import MeteredEmbedder, batches
from workspaces.service import draft_tuning

logger = logging.getLogger(__name__)

MAX_DESCRIBED = 50  # figures in one document that are worth paying to describe

Sessions = repository.Sessions
Describe = Callable[[bytes], Awaitable[str]]


def _batch(paid: str, number: int) -> str:
    return f"{paid}-{number}.json"


@dataclass
class Indexer:
    storage: Storage
    sessions: Sessions
    embedder: MeteredEmbedder
    describe: Describe | None  # None: figures keep only their captions

    async def index(self, tenant_id: UUID, assistant_id: UUID, version_id: UUID) -> None:
        async with self.sessions() as session:
            set_tenant(session, tenant_id)
            tuning = await draft_tuning(session, assistant_id)
            version = await session.get(DocumentVersion, version_id)
            assert version is not None and version.storage_key is not None
            root = parsed_folder(version.storage_key)
        raw = await asyncio.to_thread(self.storage.get, f"{root}/parsed.json")
        document = ParsedDocument.model_validate_json(raw)

        descriptions: dict[str, str] = {}
        if tuning.describe_figures:
            images = [element.image for element in document.elements if element.image]
            descriptions = await self._descriptions(
                root, images[:MAX_DESCRIBED], tenant_id, version_id
            )
        pieces = chunk_document(document, descriptions, tuning.chunk_tokens)
        if not pieces:
            raise ParseError("unreadable")
        paid = f"{root}/vectors-{self.embedder.model_id}"
        vectors = await self._vectors(tenant_id, assistant_id, version_id, pieces, paid)

        model = self.embedder.model_id
        chunks = [
            Chunk(
                tenant_id=tenant_id,
                document_version_id=version_id,
                ordinal=ordinal,
                heading=piece.heading,
                page=piece.page,
                content=piece.content,
                token_count=piece.token_count,
                embedding=vectors[piece.content_hash],
                embedding_model=model,
                kind=piece.kind,
                content_hash=piece.content_hash,
                image_key=f"{root}/{piece.image}" if piece.image else None,
            )
            for ordinal, piece in enumerate(pieces)
        ]
        async with self.sessions() as session:
            set_tenant(session, tenant_id)
            await repository.ensure_live(session, version_id)
            await repository.replace_chunks(session, version_id, model, chunks)
            await session.commit()
        await self._forget(paid)  # the database has them now

    async def _ensure_live(self, tenant_id: UUID, version_id: UUID) -> None:
        """Asked before each paid call: nothing is spent on a deleted document."""
        async with self.sessions() as session:
            set_tenant(session, tenant_id)
            await repository.ensure_live(session, version_id)

    async def _descriptions(
        self, root: str, names: list[str], tenant_id: UUID, version_id: UUID
    ) -> dict[str, str]:
        """By image name. Saved by the picture's hash, so that neither a retry nor a new
        version pays for one twice."""
        if self.describe is None:
            return {}
        saved = f"{root}/descriptions.json"
        known: dict[str, str] = {}
        if await asyncio.to_thread(self.storage.exists, saved):
            known = json.loads(await asyncio.to_thread(self.storage.get, saved))
        found: dict[str, str] = {}
        for name in names:
            image = await asyncio.to_thread(self.storage.get, f"{root}/{name}")
            digest = hashlib.sha256(image).hexdigest()
            if digest not in known:
                await self._ensure_live(tenant_id, version_id)
                known[digest] = await self._described(self.describe, image)
                await asyncio.to_thread(self.storage.put, saved, json.dumps(known).encode())
            found[name] = known[digest]
        return found

    async def _described(self, describe: Describe, image: bytes) -> str:
        try:
            return await describe(image)
        except Exception as error:
            # Refused for what it is: it would be refused every time, so go without it.
            if getattr(error, "status_code", None) not in (400, 413):
                raise
            logger.warning("a figure could not be described")
            return ""

    async def _vectors(
        self, tenant_id: UUID, assistant_id: UUID, version_id: UUID, pieces: list[Piece], paid: str
    ) -> dict[bytes, list[float]]:
        """Text seen before keeps its vector; only new text is paid for."""
        wanted = {piece.content_hash: piece.content for piece in pieces}
        async with self.sessions() as session:
            set_tenant(session, tenant_id)
            vectors = await repository.known_vectors(
                session, assistant_id, self.embedder.model_id, list(wanted)
            )
        # Batches an earlier attempt paid for before it failed.
        saved = await asyncio.to_thread(self._paid_batches, paid)
        for batch in saved:
            stored = json.loads(await asyncio.to_thread(self.storage.get, batch))
            vectors.update({bytes.fromhex(digest): vector for digest, vector in stored.items()})
        new = [digest for digest in wanted if digest not in vectors]
        done, number = 0, len(saved)
        for texts in batches([wanted[digest] for digest in new]):
            made: dict[str, list[float]] = {}
            await self._ensure_live(tenant_id, version_id)
            for vector in await self.embedder.embed(texts):
                vectors[new[done]] = vector
                made[new[done].hex()] = vector
                done += 1
            await asyncio.to_thread(self._keep, _batch(paid, number), made)
            number += 1
        return vectors

    def _paid_batches(self, paid: str) -> list[str]:
        found: list[str] = []
        while self.storage.exists(_batch(paid, len(found))):
            found.append(_batch(paid, len(found)))
        return found

    def _keep(self, key: str, made: dict[str, list[float]]) -> None:
        self.storage.put(key, json.dumps(made).encode())

    async def _forget(self, paid: str) -> None:
        """The chunks are saved: a file left behind must not fail the document."""
        try:
            for batch in reversed(await asyncio.to_thread(self._paid_batches, paid)):
                await asyncio.to_thread(self.storage.delete, batch)
        except StorageUnavailableError:
            logger.warning("paid vectors were not removed")
