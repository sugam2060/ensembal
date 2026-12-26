"""Taking in a PDF: check it, keep it, then parse it in the worker."""

import asyncio
import hashlib
import logging
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial
from uuid import UUID, uuid4

from sqlalchemy import Row
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel.ext.asyncio.session import AsyncSession

from billing.service import CreditService
from core.config import get_settings
from core.errors import (
    ConflictError,
    InsufficientCreditError,
    InvalidInputError,
    NotFoundError,
    StorageUnavailableError,
)
from core.storage import Storage
from database.db_engine import set_tenant
from database.schema import Assistant, Chunk, Document, DocumentVersion, Tenant
from evals.cases import CaseService
from ingestion import repository
from ingestion.carrying import Carrier
from ingestion.keys import original_key, parsed_folder
from ingestion.limits import RejectedFile, page_count
from ingestion.schemas import ParsedFile, ParseError, ParseJob

logger = logging.getLogger(__name__)

Sessions = async_sessionmaker[AsyncSession]
Started = Callable[[ParseJob], Awaitable[None]]
# tenant, assistant, version
Indexer = Callable[[UUID, UUID, UUID], Awaitable[None]]
# tenant, assistant, file, the pages to read, a job already sent, how to save a new one
Parser = Callable[[UUID, UUID, bytes, list[int], ParseJob | None, Started], Awaitable[ParsedFile]]


# Failures after which collecting the same job again cannot help.
USELESS_JOB = ("unreadable", "job_lost")


def _parsed_json(original: str) -> str:
    return f"{parsed_folder(original)}/parsed.json"


async def _read(
    parse: Parser,
    tenant_id: UUID,
    assistant_id: UUID,
    data: bytes,
    job: ParseJob | None,
    started: Started,
    ensure_live: Callable[[], Awaitable[None]],
    pages: list[int],
) -> ParsedFile:
    if job is None:  # one already sent is billed: collect it, and settle its hold
        await ensure_live()
    return await parse(tenant_id, assistant_id, data, pages, job, started)


@dataclass(frozen=True)
class Registered:
    version_id: UUID
    number: int
    queued: bool  # False when the file has not changed


class IngestionService:
    def __init__(self, storage: Storage, credit: CreditService) -> None:
        self.storage = storage
        self.credit = credit

    async def replace(
        self,
        session: AsyncSession,
        tenant_id: UUID,
        assistant_id: UUID,
        document_id: UUID,
        data: bytes,
    ) -> Registered:
        """A new version of this document, whatever the file is called."""
        document = await repository.document_of(session, assistant_id, document_id)
        if document is None:
            raise NotFoundError("document not found")
        return await self.register(session, tenant_id, assistant_id, document.title, data)

    async def delete(
        self,
        session: AsyncSession,
        tenant_id: UUID,
        assistant_id: UUID,
        document_id: UUID,
    ) -> None:
        """The text and vectors go now; the worker removes the files, and retries if it must."""
        document = await repository.document_of(session, assistant_id, document_id)
        if document is None:
            raise NotFoundError("document not found")
        await CaseService().forget_document(session, assistant_id, document_id)
        document.deleted_at = datetime.now(UTC)
        await repository.delete_chunks(session, document_id)
        for version in await repository.versions_of_document(session, document_id):
            version.content_deleted_at = document.deleted_at
            await repository.queue_parsing(session, tenant_id, version.id)
        await session.commit()
        logger.info("document %s deleted", document_id)

    async def register(
        self, session: AsyncSession, tenant_id: UUID, assistant_id: UUID, title: str, data: bytes
    ) -> Registered:
        """A file with the same name is a new version of that document."""
        if await session.get(Assistant, assistant_id) is None:
            raise NotFoundError("assistant not found")
        await self.credit.require_credit(session, assistant_id)
        try:
            pages = page_count(data)
        except RejectedFile as error:
            raise InvalidInputError(str(error)) from error
        digest = hashlib.sha256(data).digest()

        document = await repository.document_named(session, assistant_id, title)
        number = 1
        if document is None:
            document = Document(tenant_id=tenant_id, assistant_id=assistant_id, title=title)
            session.add(document)
            try:
                await session.flush()
            except IntegrityError as error:  # the same name, uploaded at the same moment
                raise ConflictError("this file is being uploaded already") from error
        elif latest := await repository.latest_version(session, document.id):
            same = latest.content_sha256 == digest
            if same and (again := await self._continue(session, tenant_id, latest)):
                return again
            number = latest.number + 1

        assistant = await session.get(Assistant, assistant_id)
        account = await session.get(Tenant, tenant_id)
        assert assistant is not None and account is not None
        version_id = uuid4()
        key = original_key(
            get_settings().storage_prefix,
            (account.name, tenant_id),
            (assistant.name, assistant_id),
            title,
            document.id,
            number,
        )
        version = DocumentVersion(
            id=version_id,
            tenant_id=tenant_id,
            assistant_id=assistant_id,
            document_id=document.id,
            number=number,
            storage_key=key,
            media_type="application/pdf",
            size_bytes=len(data),
            page_count=pages,
            content_sha256=digest,
        )
        session.add(version)
        try:
            await session.flush()  # claims the version number, and with it the key
        except IntegrityError as error:
            raise ConflictError("this file is being uploaded already") from error
        await session.commit()
        try:  # no transaction, and so no pooled connection, waits on the upload
            await asyncio.to_thread(self.storage.put, key, data)
        except StorageUnavailableError:
            version.status, version.error_code = "failed", "storage"
            # If it was deleted meanwhile, this removes anything that did get written.
            await repository.queue_parsing(session, tenant_id, version_id)
            await session.commit()
            raise
        await repository.queue_parsing(session, tenant_id, version_id)
        await session.commit()
        return Registered(version_id, number, queued=True)

    async def _continue(
        self, session: AsyncSession, tenant_id: UUID, latest: DocumentVersion
    ) -> Registered | None:
        """The same file again. None if it has to be parsed (and paid for) anew."""
        number, version_id = latest.number, latest.id
        if latest.status == "ready" and await repository.has_chunks(session, version_id):
            return Registered(version_id, number, queued=False)
        collectable = latest.parse_job_id is not None  # sent and paid: asking again is free
        original = latest.storage_key
        if latest.status != "ready" and not (original and await self._has(original)):
            return None  # the file is not in this storage: upload it as a new version
        parsed = original is not None and await self._has(_parsed_json(original))
        if latest.status == "failed" and not (parsed or collectable):
            return None
        # Parsed but not indexed, or its job may be lost: an extra one does nothing.
        if latest.status in ("failed", "ready"):
            latest.status, latest.error_code = "pending", None
        await repository.queue_parsing(session, tenant_id, version_id)
        await session.commit()
        return Registered(version_id, number, queued=True)

    async def _has(self, key: str) -> bool:
        return await asyncio.to_thread(self.storage.exists, key)

    async def process(
        self,
        sessions: Sessions,
        tenant_id: UUID,
        version_id: UUID,
        *,
        parse: Parser,
        index: Indexer,
        parser_version: str,
    ) -> None:
        """Run by the worker. No transaction is open while parsing."""
        if await self._purged(sessions, tenant_id, version_id):
            return
        async with sessions() as session:
            set_tenant(session, tenant_id)
            version = await session.get(DocumentVersion, version_id)
            done = ("ready", "failed")  # a failed one is retried only by uploading again
            if version is None or version.status in done or version.storage_key is None:
                return
            key, assistant_id = version.storage_key, version.assistant_id
            pages = version.page_count or 1
            job = None
            if version.parse_job_id and version.parse_reservation_id:
                job = ParseJob(version.parse_job_id, version.parse_reservation_id)
            older = await repository.earlier_versions(session, version.document_id, version.number)
            document_id = version.document_id
            version.status = "processing"
            await session.commit()

        async def ensure_live() -> None:
            async with sessions() as session:
                set_tenant(session, tenant_id)
                await repository.ensure_live(session, version_id)

        async def started(new: ParseJob) -> None:
            async with sessions() as session:
                set_tenant(session, tenant_id)
                row = await session.get(DocumentVersion, version_id)
                assert row is not None
                row.parse_job_id, row.parse_reservation_id = new.job_id, new.reservation_id
                await session.commit()

        error_code: str | None = "internal"
        try:
            if not await self._has(_parsed_json(key)):  # parsed already: paid already
                data = await asyncio.to_thread(self.storage.get, key)
                read = partial(
                    _read, parse, tenant_id, assistant_id, data, job, started, ensure_live
                )
                carrier = Carrier(self.storage, parser_version)
                await carrier.parse(key, older, data, pages, job is not None, read)
            await index(tenant_id, assistant_id, version_id)
            error_code = None
        except ParseError as error:
            error_code = error.code
            logger.warning("document version %s not parsed: %s", version_id, error.code)
        except InsufficientCreditError:
            error_code = "insufficient_credit"
        finally:
            # Also after an unexpected error, so the row never stays "processing".
            async with sessions() as session:
                set_tenant(session, tenant_id)
                await repository.lock_document_of(session, version_id)
                version = await session.get(DocumentVersion, version_id)
                if version is not None:
                    version.status = "failed" if error_code else "ready"
                    version.error_code = error_code
                    if error_code in USELESS_JOB:  # the next upload parses afresh
                        version.parse_job_id = version.parse_reservation_id = None
                    if not error_code:  # in the same transaction: never both, never neither
                        await session.flush()
                        await repository.delete_superseded(session, document_id)
                    await session.commit()

    async def _purged(self, sessions: Sessions, tenant_id: UUID, version_id: UUID) -> bool:
        """For a deleted document: remove what is left of this version. Jobs run one at a
        time, so nothing is still writing it."""
        async with sessions() as session:
            set_tenant(session, tenant_id)
            version = await session.get(DocumentVersion, version_id)
            if version is None or version.content_deleted_at is None:
                return False
            key = version.storage_key
            # A job that was running when it was deleted can have added some since.
            await repository.delete_chunks(session, version.document_id)
            await session.commit()
        if key and key.endswith("/original.pdf"):
            folder = key.removesuffix("/original.pdf")
            await asyncio.to_thread(self.storage.delete_folder, folder)
        return True

    async def give_up(self, sessions: Sessions, tenant_id: UUID, version_id: UUID) -> None:
        """For a file whose job keeps taking the worker down."""
        async with sessions() as session:
            set_tenant(session, tenant_id)
            version = await session.get(DocumentVersion, version_id)
            if version is not None and version.content_deleted_at is not None:
                # Its files still have to go: a new job tries again.
                await repository.queue_parsing(session, tenant_id, version_id)
                await session.commit()
            elif version is not None and version.status != "ready":
                version.status, version.error_code = "failed", "internal"
                await session.commit()

    async def overview(
        self, session: AsyncSession, assistant_id: UUID
    ) -> Sequence[tuple[Document, DocumentVersion, int]]:
        return await repository.documents_of(session, assistant_id)

    async def chunks(
        self, session: AsyncSession, assistant_id: UUID, document_id: UUID, offset: int, limit: int
    ) -> tuple[int, Sequence[Chunk]]:
        document = await session.get(Document, document_id)
        if document is None or document.assistant_id != assistant_id or document.deleted_at:
            raise NotFoundError("document not found")
        return await repository.chunks_of(session, assistant_id, document_id, offset, limit)

    async def list_for(
        self, session: AsyncSession, assistant_id: UUID
    ) -> Sequence[Row[tuple[object, ...]]]:
        return await repository.versions_of(session, assistant_id)


async def hold_documents(session: AsyncSession, assistant_id: UUID) -> None:
    """Until the caller commits, no document changes and no old chunks are removed."""
    await repository.lock_documents(session, assistant_id)
