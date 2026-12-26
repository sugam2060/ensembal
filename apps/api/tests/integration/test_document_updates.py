"""A new version of a document pays for what changed, and the old chunks go."""

from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import UUID

import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas
from tests.integration.test_ingestion import (
    PAGE_NANOS,
    Cloud,
    Embeddings,
    chunks,
    funded,
    register,
    run_worker,
    service,
    spent,
    use,
    version,
)

from core.config import get_settings
from core.errors import NotFoundError
from database.db_engine import get_session_factory, set_tenant
from database.schema import AssistantVersion, AssistantVersionDocument
from ingestion.pages import fingerprints, matches
from ingestion.service import Registered

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("database")]


@pytest.fixture(autouse=True)
def storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(get_settings(), "storage_dir", tmp_path)
    return tmp_path


def manual(*bodies: str, title: str = "") -> bytes:
    """One page per body, numbered in the footer as manuals are."""
    out = BytesIO()
    page = Canvas(out, pagesize=A4)
    page.setTitle(title)
    for number, body in enumerate(bodies, start=1):
        page.drawString(72, 400, body)
        page.drawString(290, 20, f"page {number}")
        page.showPage()
    page.save()
    return out.getvalue()


class Reader(Cloud):
    """Answers for the pages asked for, with one paragraph each, and can add a figure."""

    def __init__(self, data: dict[int, str]) -> None:
        super().__init__()
        self.words = data
        self.asked: list[list[int]] = []

    async def create(self, **options: Any) -> SimpleNamespace:
        self.asked.append([int(n) for n in options["page_ranges"]["target_pages"].split(",")])
        return await super().create(**options)

    async def get(self, job_id: str, **_: object) -> SimpleNamespace:
        pages = [
            SimpleNamespace(
                success=True,
                page_number=n,
                items=[SimpleNamespace(type="text", md=self.words[n])],
            )
            for n in self.asked[-1]
        ]
        return SimpleNamespace(items=SimpleNamespace(pages=pages), images_content_metadata=None)


async def contents(tenant_id: UUID, done: Registered) -> str:
    return " ".join(c.content for c in await chunks(tenant_id, done.version_id))


async def upload(
    root: Path,
    tenant_id: UUID,
    assistant: UUID,
    monkeypatch: pytest.MonkeyPatch,
    openai: Embeddings,
    *bodies: str,
) -> tuple[Registered, Reader]:
    reader = Reader(dict(enumerate(bodies, start=1)))
    use(reader, monkeypatch, openai)
    done = await register(root, tenant_id, assistant, manual(*bodies))
    await run_worker()
    row = await version(tenant_id, done.version_id)
    assert (row.status, row.error_code) == ("ready", None)
    return done, reader


async def test_pages_are_known_by_what_they_say_not_where_they_are() -> None:
    old = fingerprints(manual("one", "two", "three"))

    assert matches(fingerprints(manual("one", "two", "three", title="resaved")), old) == {
        1: 1,
        2: 2,
        3: 3,
    }
    assert matches(fingerprints(manual("one", "2", "three")), old) == {1: 1, 3: 3}
    assert matches(fingerprints(manual("one", "new", "two", "three")), old) == {1: 1, 3: 2, 4: 3}


async def test_an_edit_and_an_inserted_page_are_the_only_pages_read_and_paid(
    storage: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tenant_id, assistant = await funded()
    openai = Embeddings()
    first, _ = await upload(storage, tenant_id, assistant, monkeypatch, openai, "alpha", "beta")
    before, sent = (await spent(tenant_id, assistant))[0], len(openai.texts)

    second, reader = await upload(
        storage, tenant_id, assistant, monkeypatch, openai, "alpha", "inserted", "beta"
    )

    assert reader.asked == [[2]]
    paid = (await spent(tenant_id, assistant))[0] - before
    assert PAGE_NANOS <= paid < 2 * PAGE_NANOS
    words = await contents(tenant_id, second)
    assert "alpha" in words and "inserted" in words and "beta" in words
    assert len(openai.texts) > sent  # the changed text only, not the whole document again
    assert await chunks(tenant_id, first.version_id) == []  # replaced


async def test_a_resaved_file_is_not_sent_to_the_parser(
    storage: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tenant_id, assistant = await funded()
    openai = Embeddings()
    await upload(storage, tenant_id, assistant, monkeypatch, openai, "alpha", "beta")
    before, sent = await spent(tenant_id, assistant), len(openai.texts)
    reader = Reader({})
    use(reader, monkeypatch, openai)

    done = await register(storage, tenant_id, assistant, manual("alpha", "beta", title="v2"))
    await run_worker()

    assert done.number == 2 and reader.asked == []
    assert (await version(tenant_id, done.version_id)).status == "ready"
    assert await spent(tenant_id, assistant) == before and len(openai.texts) == sent


async def test_a_failed_new_version_keeps_the_old_chunks(
    storage: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tenant_id, assistant = await funded()
    first, _ = await upload(storage, tenant_id, assistant, monkeypatch, Embeddings(), "alpha")
    use(Cloud("FAILED"), monkeypatch)

    await register(storage, tenant_id, assistant, manual("changed"))
    await run_worker()

    assert await chunks(tenant_id, first.version_id)


async def test_chunks_a_frozen_assistant_version_uses_are_kept(
    storage: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tenant_id, assistant = await funded()
    openai = Embeddings()
    first, _ = await upload(storage, tenant_id, assistant, monkeypatch, openai, "alpha")
    async with get_session_factory()() as session:
        set_tenant(session, tenant_id)
        draft = AssistantVersion(
            tenant_id=tenant_id,
            assistant_id=assistant,
            number=1,
            instructions="help",
            model=get_settings().answer_model,
            retrieval_settings={},
        )
        session.add(draft)
        await session.flush()
        session.add(
            AssistantVersionDocument(
                tenant_id=tenant_id,
                assistant_id=assistant,
                assistant_version_id=draft.id,
                document_version_id=first.version_id,
            )
        )
        await session.flush()
        draft.status, draft.frozen_at = "frozen", datetime.now(UTC)
        await session.commit()

    second, _ = await upload(storage, tenant_id, assistant, monkeypatch, openai, "omega")

    assert await chunks(tenant_id, first.version_id)
    assert await chunks(tenant_id, second.version_id)


async def test_a_document_is_replaced_by_id_and_only_by_its_own_assistant(
    storage: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tenant_id, assistant = await funded()
    other, theirs = await funded()
    openai = Embeddings()
    first, _ = await upload(storage, tenant_id, assistant, monkeypatch, openai, "alpha")
    document_id = (await version(tenant_id, first.version_id)).document_id

    for account, workspace in ((other, theirs), (tenant_id, theirs)):
        async with get_session_factory()() as session:
            set_tenant(session, account)
            with pytest.raises(NotFoundError):
                await service(storage).replace(
                    session, account, workspace, document_id, manual("x")
                )
    async with get_session_factory()() as session:
        set_tenant(session, tenant_id)
        done = await service(storage).replace(
            session, tenant_id, assistant, document_id, manual("renamed file")
        )

    row = await version(tenant_id, done.version_id)
    assert done.number == 2 and row.document_id == document_id


def with_edge_and_field(footer: str, value: str = "") -> bytes:
    out = BytesIO()
    page = Canvas(out, pagesize=A4)
    page.drawString(72, 400, "Returns")
    page.drawString(72, 20, footer)
    if value:
        page.acroForm.textfield(name="days", value=value, x=72, y=300)
    page.showPage()
    page.save()
    return out.getvalue()


async def test_an_edit_at_the_edge_or_in_a_form_field_is_a_change() -> None:
    def same(one: bytes, other: bytes) -> bool:
        return fingerprints(one) == fingerprints(other)

    assert not same(with_edge_and_field("Refunds in 30 days"), with_edge_and_field("in 14 days"))
    assert not same(with_edge_and_field("x", "30"), with_edge_and_field("x", "14"))
    assert same(with_edge_and_field("Page 3 of 9"), with_edge_and_field("Page 4 of 10"))


async def test_a_page_removed_and_brought_back_is_not_read_again(
    storage: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tenant_id, assistant = await funded()
    openai = Embeddings()
    await upload(storage, tenant_id, assistant, monkeypatch, openai, "alpha", "beta")
    await upload(storage, tenant_id, assistant, monkeypatch, openai, "alpha")
    reader = Reader({})
    use(reader, monkeypatch, openai)

    done = await register(storage, tenant_id, assistant, manual("alpha", "beta", title="back"))
    await run_worker()

    assert reader.asked == [] and "beta" in await contents(tenant_id, done)


async def test_a_partial_result_counted_from_one_is_put_in_its_place(
    storage: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class FromOne(Reader):
        async def get(self, job_id: str, **_: object) -> SimpleNamespace:
            result = await super().get(job_id)
            for number, page in enumerate(result.items.pages, start=1):
                page.page_number = number
            return result

    tenant_id, assistant = await funded()
    openai = Embeddings()
    await upload(storage, tenant_id, assistant, monkeypatch, openai, "alpha", "beta")
    use(FromOne({2: "gamma"}), monkeypatch, openai)

    done = await register(storage, tenant_id, assistant, manual("alpha", "gamma"))
    await run_worker()

    words = await contents(tenant_id, done)
    assert "alpha" in words and "gamma" in words and "beta" not in words


async def delete(root: Path, tenant_id: UUID, assistant: UUID, document_id: UUID) -> None:
    async with get_session_factory()() as session:
        set_tenant(session, tenant_id)
        await service(root).delete(session, tenant_id, assistant, document_id)


def files(root: Path) -> list[Path]:
    return [path for path in root.rglob("*") if path.is_file()]


async def test_deleting_removes_chunks_at_once_and_files_in_the_worker(
    storage: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tenant_id, assistant = await funded()
    openai = Embeddings()
    first, _ = await upload(storage, tenant_id, assistant, monkeypatch, openai, "alpha")
    second, _ = await upload(storage, tenant_id, assistant, monkeypatch, openai, "beta")
    document_id = (await version(tenant_id, first.version_id)).document_id
    other, theirs = await funded()
    with pytest.raises(NotFoundError):
        await delete(storage, other, theirs, document_id)
    with pytest.raises(NotFoundError):
        await delete(storage, tenant_id, theirs, document_id)

    await delete(storage, tenant_id, assistant, document_id)

    assert await chunks(tenant_id, second.version_id) == []
    with pytest.raises(NotFoundError):
        await delete(storage, tenant_id, assistant, document_id)
    # The same name again, before the worker has tidied up, is a new document.
    again = await register(storage, tenant_id, assistant, manual("gamma"))
    use(Reader({1: "gamma"}), monkeypatch, openai)
    await run_worker()

    row = await version(tenant_id, again.version_id)
    assert (again.number, row.status) == (1, "ready") and row.document_id != document_id
    assert row.storage_key and (storage / row.storage_key).is_file()
    gone = (await version(tenant_id, first.version_id)).storage_key
    assert gone and files((storage / gone).parent.parent) == []


async def test_a_document_deleted_before_processing_is_never_sent_or_charged(
    storage: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tenant_id, assistant = await funded()
    reader = Reader({1: "alpha"})
    use(reader, monkeypatch, Embeddings())
    done = await register(storage, tenant_id, assistant, manual("alpha"))
    document_id = (await version(tenant_id, done.version_id)).document_id

    await delete(storage, tenant_id, assistant, document_id)
    await run_worker()

    assert reader.asked == [] and await spent(tenant_id, assistant) == (0, 0)
    assert files(storage) == []


async def test_a_document_deleted_while_being_parsed_costs_nothing_further(
    storage: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tenant_id, assistant = await funded()
    openai = Embeddings()

    class DeletedMeanwhile(Reader):
        async def get(self, job_id: str, **_: object) -> SimpleNamespace:
            row = await version(tenant_id, done.version_id)
            await delete(storage, tenant_id, assistant, row.document_id)
            return await super().get(job_id)

    use(DeletedMeanwhile({1: "alpha"}), monkeypatch, openai)
    done = await register(storage, tenant_id, assistant, manual("alpha"))

    await run_worker()

    assert openai.texts == [] and await chunks(tenant_id, done.version_id) == []
    assert files(storage) == []
    # The parse was already under way, and is the whole charge.
    assert await spent(tenant_id, assistant) == (PAGE_NANOS, 0)
