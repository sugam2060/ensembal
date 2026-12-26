"""Registering a PDF and the worker's job, with a stand-in for the parser."""

from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import UUID

import pytest
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlmodel import col, select
from tests import pdfs
from tests.integration.credit_helpers import CREDIT, funded_account, money

import cli
from billing.service import CreditService
from core.config import get_settings
from core.errors import (
    InsufficientCreditError,
    InvalidInputError,
    NotFoundError,
    StorageUnavailableError,
)
from core.storage import LocalStorage
from database.db_engine import get_session_factory, set_tenant
from database.schema import Chunk, DocumentVersion
from ingestion.keys import parsed_folder
from ingestion.schemas import ParsedDocument
from ingestion.service import IngestionService, Registered
from jobs import open_worker
from llm import factory, parsing

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("database")]


@pytest.fixture(autouse=True)
def storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(get_settings(), "storage_dir", tmp_path)
    return tmp_path


PAGE_NANOS = 12_500_000


class Cloud:
    """Stands in for LlamaParse: records what it was sent and answers, or fails."""

    def __init__(self, outcome: str | Exception = "COMPLETED") -> None:
        self.outcome = outcome
        self.uploads = 0
        self.pages = 1
        self.sent: dict[str, Any] = {}
        self.parsing = self

    def with_options(self, **_: object) -> "Cloud":
        return self

    async def create(self, **options: Any) -> SimpleNamespace:
        self.sent = options
        self.uploads += 1
        return SimpleNamespace(id="job-1")

    async def wait_for_completion(self, job_id: str, **_: object) -> SimpleNamespace:
        # Like the real one, a failed or unfinished job is returned, not raised.
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return SimpleNamespace(status=self.outcome)

    async def get(self, job_id: str, **_: object) -> SimpleNamespace:
        items = [
            SimpleNamespace(type="heading", value="Returns", level=1),
            SimpleNamespace(type="header", md="Acme manual"),
            SimpleNamespace(type="text", md="Thirty days."),
            SimpleNamespace(type="table", md="|a|"),
            SimpleNamespace(type="image", url="../x/p1.png", caption="Figure 1"),
        ]
        pages = [
            SimpleNamespace(success=True, page_number=n, items=items if n == 1 else [])
            for n in range(1, self.pages + 1)
        ]
        return SimpleNamespace(items=SimpleNamespace(pages=pages), images_content_metadata=None)


EMBED_NANOS = 20  # per token, text-embedding-3-small in the catalogue


class Embeddings:
    """Stands in for OpenAI: one short vector per text, one token per text."""

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.texts: list[str] = []
        self.embeddings = self

    async def create(self, *, model: str, input: list[str]) -> SimpleNamespace:
        if self.error:
            raise self.error
        self.texts += input
        data = [SimpleNamespace(index=i, embedding=[0.1, 0.2]) for i in range(len(input))]
        return SimpleNamespace(data=data, usage=SimpleNamespace(total_tokens=1000 * len(input)))


def use(cloud: Cloud, monkeypatch: pytest.MonkeyPatch, openai: Embeddings | None = None) -> None:
    openai = openai or Embeddings()
    monkeypatch.setattr(get_settings(), "openai_api_key", SecretStr("test"))
    monkeypatch.setattr(factory, "AsyncOpenAI", lambda **_: openai)
    monkeypatch.setattr(get_settings(), "llama_cloud_api_key", SecretStr("test"))
    monkeypatch.setattr(factory, "AsyncLlamaCloud", lambda **_: cloud)

    async def figures(self: object, result: object) -> dict[str, bytes]:
        return {"p1.png": b"png"}

    monkeypatch.setattr(parsing.MeteredParser, "_download", figures)


async def run_worker() -> None:
    async with open_worker() as app:
        await app.run_worker_async(
            wait=False, queues=["ingestion"], listen_notify=False, install_signal_handlers=False
        )


def embedded(openai: "Embeddings") -> int:
    return len(openai.texts) * 1000 * EMBED_NANOS


async def chunks(tenant_id: UUID, version_id: UUID) -> list[Chunk]:
    async with get_session_factory()() as session:
        set_tenant(session, tenant_id)
        query = select(Chunk).where(Chunk.document_version_id == version_id)
        return list((await session.exec(query.order_by(col(Chunk.ordinal)))).all())


async def spent(tenant_id: UUID, assistant: UUID) -> tuple[int, int]:
    balance, held = (await money(tenant_id))[2][assistant]
    return 5 * CREDIT - balance, held


def service(root: Path) -> IngestionService:
    return IngestionService(LocalStorage(root), CreditService())


async def funded() -> tuple[UUID, UUID]:
    tenant_id, (assistant,) = await funded_account(10, "A")
    await cli.main(["allocate", str(tenant_id), str(assistant), "5"])
    return tenant_id, assistant


async def register(root: Path, tenant_id: UUID, assistant: UUID, data: bytes) -> Registered:
    async with get_session_factory()() as session:
        set_tenant(session, tenant_id)
        return await service(root).register(session, tenant_id, assistant, "guide.pdf", data)


async def version(tenant_id: UUID, version_id: UUID) -> DocumentVersion:
    async with get_session_factory()() as session:
        set_tenant(session, tenant_id)
        row = await session.get(DocumentVersion, version_id)
        assert row is not None
        return row


async def test_the_worker_parses_and_charges_by_the_page(
    storage: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tenant_id, assistant = await funded()
    cloud, openai = Cloud(), Embeddings()
    cloud.pages = 2
    use(cloud, monkeypatch, openai)
    done = await register(storage, tenant_id, assistant, pdfs.pages(2))
    assert (await version(tenant_id, done.version_id)).status == "pending"

    await run_worker()

    row = await version(tenant_id, done.version_id)
    assert (row.status, row.page_count, row.error_code) == ("ready", 2, None)
    assert await spent(tenant_id, assistant) == (2 * PAGE_NANOS + embedded(openai), 0)
    stored = await chunks(tenant_id, done.version_id)
    assert [c.kind for c in stored] == ["text", "table", "figure"]
    assert stored[0].heading == "Returns" and stored[0].content == "Returns\n\nThirty days."
    assert stored[2].image_key and stored[2].page == 1
    assert {c.embedding_model for c in stored} == {"text-embedding-3-small"}
    assert cloud.sent["tier"] == "agentic" and cloud.sent["disable_cache"] is True
    assert cloud.sent["upload_file"][0] == "document.pdf"  # not the user's file name
    key = (await version(tenant_id, done.version_id)).storage_key
    document = (await version(tenant_id, done.version_id)).document_id
    assert key == (
        f"ensemble/acme-{tenant_id.hex[:8]}/a-{assistant.hex[:8]}/"
        f"guide.pdf-{document.hex[:8]}/v1/original.pdf"
    )
    folder = storage / parsed_folder(key)
    parsed = ParsedDocument.model_validate_json((folder / "parsed.json").read_text("utf-8"))
    assert [e.kind for e in parsed.elements] == ["heading", "text", "table", "figure"]
    assert (folder / str(parsed.elements[-1].image)).read_bytes() == b"png"


@pytest.mark.parametrize(
    ("outcome", "code", "charged", "still_held"),
    [
        ("FAILED", "unreadable", 0, 0),
        ("CANCELLED", "unreadable", 0, 0),
        ("RUNNING", "timeout", 0, PAGE_NANOS),
        (RuntimeError("secret words"), "provider", 0, PAGE_NANOS),
    ],
)
async def test_a_failed_parse_is_recorded_and_billed_only_if_it_might_be(
    storage: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    outcome: str | Exception,
    code: str,
    charged: int,
    still_held: int,
) -> None:
    tenant_id, assistant = await funded()
    use(Cloud(outcome), monkeypatch)
    data = pdfs.pages(1)
    done = await register(storage, tenant_id, assistant, data)

    await run_worker()

    row = await version(tenant_id, done.version_id)
    assert (row.status, row.error_code) == ("failed", code)
    assert await spent(tenant_id, assistant) == (charged, still_held)
    assert "secret words" not in caplog.text
    # A job that may still finish is collected again; a useless one is replaced.
    expected = 2 if code == "unreadable" else 1
    assert (await register(storage, tenant_id, assistant, data)).number == expected


async def test_a_retried_job_is_collected_not_sent_and_charged_again(
    storage: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tenant_id, assistant = await funded()
    cloud, openai = Cloud(), Embeddings()
    use(cloud, monkeypatch, openai)
    data = pdfs.pages(1)
    done = await register(storage, tenant_id, assistant, data)
    await run_worker()
    async with get_session_factory()() as session:  # as a crash before saving leaves it
        set_tenant(session, tenant_id)
        row = await session.get(DocumentVersion, done.version_id)
        assert row is not None
        row.status = "processing"
        await session.commit()

    again = await register(storage, tenant_id, assistant, data)
    await run_worker()

    assert again.queued and again.version_id == done.version_id
    assert cloud.uploads == 1
    assert await spent(tenant_id, assistant) == (PAGE_NANOS + embedded(openai), 0)
    assert len(openai.texts) == 3  # the second run reused every vector
    assert (await version(tenant_id, done.version_id)).status == "ready"


async def test_a_completed_job_with_no_pages_is_not_ready(
    storage: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tenant_id, assistant = await funded()
    cloud = Cloud()
    cloud.pages = 0
    use(cloud, monkeypatch)
    done = await register(storage, tenant_id, assistant, pdfs.pages(1))

    await run_worker()

    assert (await version(tenant_id, done.version_id)).status == "failed"


async def test_a_file_the_assistant_cannot_afford_is_not_sent(
    storage: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tenant_id, assistant = await funded()
    cloud = Cloud()
    use(cloud, monkeypatch)
    done = await register(storage, tenant_id, assistant, pdfs.pages(10))  # 12.5 of 5 credits

    await run_worker()

    assert (await version(tenant_id, done.version_id)).error_code == "insufficient_credit"
    assert cloud.sent == {}


async def test_without_a_key_nothing_is_sent_or_charged(storage: Path) -> None:
    tenant_id, assistant = await funded()
    done = await register(storage, tenant_id, assistant, pdfs.pages(1))

    await run_worker()

    assert (await version(tenant_id, done.version_id)).error_code == "not_configured"
    assert await spent(tenant_id, assistant) == (0, 0)


async def test_the_same_file_again_does_nothing_and_a_changed_one_is_a_new_version(
    storage: Path,
) -> None:
    tenant_id, assistant = await funded()
    original = pdfs.pages(1)

    first = await register(storage, tenant_id, assistant, original)
    again = await register(storage, tenant_id, assistant, original)
    changed = await register(storage, tenant_id, assistant, pdfs.pages(2))

    assert (first.number, first.queued) == (1, True)
    assert again == Registered(first.version_id, 1, queued=True)  # still waiting
    assert (changed.number, changed.queued) == (2, True)


async def test_without_credit_nothing_is_taken_in(storage: Path) -> None:
    tenant_id, (assistant,) = await funded_account(10, "A")

    with pytest.raises(InsufficientCreditError):
        await register(storage, tenant_id, assistant, pdfs.pages(1))

    assert not any(storage.iterdir())  # noqa: ASYNC240


async def test_bad_files_and_other_accounts_are_refused(storage: Path) -> None:
    tenant_id, assistant = await funded()
    other, theirs = await funded()

    with pytest.raises(InvalidInputError):
        await register(storage, tenant_id, assistant, b"not a pdf")
    with pytest.raises(NotFoundError):
        await register(storage, tenant_id, theirs, pdfs.pages(1))
    async with get_session_factory()() as session:
        set_tenant(session, tenant_id)
        with pytest.raises(DBAPIError, match="not the current account"):
            connection = await session.connection()
            await connection.execute(
                text("SELECT queue_ingestion(:t, gen_random_uuid())"), {"t": other}
            )
    async with get_session_factory()() as session:
        set_tenant(session, tenant_id)
        assert (await session.exec(select(DocumentVersion))).all() == []


async def test_a_file_parsed_but_not_indexed_is_not_parsed_or_paid_for_again(
    storage: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tenant_id, assistant = await funded()
    cloud = Cloud()
    use(cloud, monkeypatch, Embeddings(RuntimeError("secret words")))
    data = pdfs.pages(1)
    done = await register(storage, tenant_id, assistant, data)
    await run_worker()
    row = await version(tenant_id, done.version_id)
    assert (row.status, row.error_code) == ("failed", "indexing_failed")

    openai = Embeddings()
    use(cloud, monkeypatch, openai)
    again = await register(storage, tenant_id, assistant, data)
    await run_worker()

    assert again.version_id == done.version_id and cloud.uploads == 1
    assert (await version(tenant_id, done.version_id)).status == "ready"
    assert len(await chunks(tenant_id, done.version_id)) == 3


async def test_a_new_version_pays_only_for_the_text_that_changed(
    storage: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tenant_id, assistant = await funded()
    openai = Embeddings()
    use(Cloud(), monkeypatch, openai)

    await register(storage, tenant_id, assistant, pdfs.pages(1))
    await run_worker()
    changed = await register(storage, tenant_id, assistant, pdfs.pages(1))
    await run_worker()

    assert changed.number == 2
    assert len(await chunks(tenant_id, changed.version_id)) == 3
    assert len(openai.texts) == 3  # the same text, so nothing new was embedded


async def test_a_job_that_was_not_collected_is_not_sent_or_paid_for_again(
    storage: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tenant_id, assistant = await funded()
    cloud = Cloud(RuntimeError("connection lost"))
    use(cloud, monkeypatch)
    data = pdfs.pages(1)
    done = await register(storage, tenant_id, assistant, data)
    await run_worker()
    assert (await version(tenant_id, done.version_id)).status == "failed"

    cloud.outcome = "COMPLETED"
    again = await register(storage, tenant_id, assistant, data)
    await run_worker()

    assert again.version_id == done.version_id and cloud.uploads == 1
    assert (await version(tenant_id, done.version_id)).status == "ready"


async def test_a_file_missing_from_storage_is_uploaded_as_a_new_version(
    storage: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """As after moving from local disk to a bucket: the old key holds nothing."""
    tenant_id, assistant = await funded()
    use(Cloud("FAILED"), monkeypatch)
    data = pdfs.pages(1)
    done = await register(storage, tenant_id, assistant, data)
    await run_worker()
    key = (await version(tenant_id, done.version_id)).storage_key
    assert key
    (storage / key).unlink()

    again = await register(storage, tenant_id, assistant, data)

    assert again.number == 2 and again.queued


async def test_an_upload_the_store_refuses_is_marked_and_can_be_sent_again(
    storage: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tenant_id, assistant = await funded()
    data = pdfs.pages(1)

    def refuse(self: LocalStorage, key: str, data: bytes) -> None:
        raise StorageUnavailableError("down")

    with monkeypatch.context() as patch:
        patch.setattr(LocalStorage, "put", refuse)
        with pytest.raises(StorageUnavailableError):
            await register(storage, tenant_id, assistant, data)
    async with get_session_factory()() as session:
        set_tenant(session, tenant_id)
        query = select(DocumentVersion).where(col(DocumentVersion.assistant_id) == assistant)
        [row] = (await session.exec(query)).all()
    assert (row.status, row.error_code) == ("failed", "storage")

    again = await register(storage, tenant_id, assistant, data)

    assert again.number == 2 and again.queued
