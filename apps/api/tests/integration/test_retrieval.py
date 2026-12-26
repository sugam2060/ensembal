"""Hybrid search with reranking, with stand-ins for OpenAI and Voyage."""

import json
from hashlib import sha256
from types import SimpleNamespace
from uuid import UUID

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import func
from sqlmodel import col, select
from tests.integration.api_helpers import running, seed_world
from tests.integration.credit_helpers import CREDIT, funded_account, money

from billing import ledger
from billing.operator import grant
from billing.service import CreditService
from core.config import get_settings
from core.errors import InsufficientCreditError, ServiceUnavailableError
from database.db_engine import get_engine, get_session_factory, set_tenant
from database.schema import Chunk, CreditReservation, Document, DocumentVersion
from llm import factory
from retrieval.service import RetrievalService, SearchResult

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("database")]

MODEL = "text-embedding-3-small"
NEAR, FAR = [1.0, 0.0], [0.0, 1.0]  # the question's vector is NEAR


class OpenAI:
    """Every question becomes NEAR. Notes whether a connection was held meanwhile."""

    def __init__(self) -> None:
        self.embeddings = self
        self.calls = 0
        self.connections_held: list[int] = []

    async def create(self, *, model: str, input: list[str]) -> SimpleNamespace:
        self.calls += 1
        self.connections_held.append(get_engine().pool.checkedout())  # type: ignore[attr-defined]
        data = [SimpleNamespace(index=i, embedding=NEAR) for i in range(len(input))]
        return SimpleNamespace(data=data, usage=SimpleNamespace(total_tokens=10))


class Voyage:
    """Scores a passage by the number after "score:" in it."""

    def __init__(self, status: int = 200) -> None:
        self.status = status
        self.rate_limited = 0  # how many requests to refuse with a 429 first
        self.requests: list[list[str]] = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        documents: list[str] = json.loads(request.content)["documents"]
        self.requests.append(documents)
        if self.rate_limited:
            self.rate_limited -= 1
            return httpx.Response(429, json={"detail": "slow down"})
        if self.status != 200:
            return httpx.Response(self.status, json={"detail": "no"})
        scores = [float(d.split("score:")[1]) if "score:" in d else 0.0 for d in documents]
        data = [{"index": i, "relevance_score": s} for i, s in enumerate(scores)]
        data.sort(key=lambda item: -item["relevance_score"])
        return httpx.Response(200, json={"data": data, "usage": {"total_tokens": 1000}})


@pytest.fixture
def openai(monkeypatch: pytest.MonkeyPatch) -> OpenAI:
    fake = OpenAI()
    monkeypatch.setattr(get_settings(), "openai_api_key", SecretStr("test"))
    monkeypatch.setattr(factory, "AsyncOpenAI", lambda **_: fake)
    return fake


async def account(*names: str, credits: int = 10) -> tuple[UUID, list[UUID]]:
    """An account whose assistants each have this much credit to spend."""
    tenant_id, assistants = await funded_account(100, *names)
    async with get_session_factory()() as session:
        set_tenant(session, tenant_id)
        for assistant in assistants if credits else []:
            await CreditService().allocate(session, tenant_id, assistant, credits * CREDIT, "test")
    return tenant_id, assistants


def no_waiting(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """The waits the reranker asks for, without sitting through them."""
    waited: list[float] = []

    async def sleep(seconds: float) -> None:
        waited.append(seconds)

    monkeypatch.setattr("llm.rerank.sleep", sleep, raising=False)
    return waited


def use_voyage(monkeypatch: pytest.MonkeyPatch, voyage: Voyage) -> Voyage:
    monkeypatch.setattr(get_settings(), "voyage_api_key", SecretStr("test"))
    transport = httpx.MockTransport(voyage.handle)
    monkeypatch.setattr(
        factory, "voyage_client", lambda key: httpx.AsyncClient(transport=transport)
    )
    return voyage


@pytest.fixture
def voyage(monkeypatch: pytest.MonkeyPatch) -> Voyage:
    return use_voyage(monkeypatch, Voyage())


async def add_document(
    tenant_id: UUID,
    assistant_id: UUID,
    title: str,
    *versions: tuple[str, list[tuple[str, list[float]]]],
) -> UUID:
    """A document with these versions, each a status and its (text, vector) chunks."""
    async with get_session_factory()() as session:
        set_tenant(session, tenant_id)
        document = Document(tenant_id=tenant_id, assistant_id=assistant_id, title=title)
        session.add(document)
        await session.flush()
        assert document.id is not None
        for number, (status, chunks) in enumerate(versions, start=1):
            version = DocumentVersion(
                tenant_id=tenant_id,
                assistant_id=assistant_id,
                document_id=document.id,
                number=number,
                storage_key="k",
                media_type="application/pdf",
                size_bytes=1,
                content_sha256=b"x",
                status=status,
            )
            session.add(version)
            await session.flush()
            assert version.id is not None
            for ordinal, (content, vector) in enumerate(chunks):
                session.add(
                    Chunk(
                        tenant_id=tenant_id,
                        document_version_id=version.id,
                        ordinal=ordinal,
                        page=ordinal + 1,
                        content=content,
                        token_count=1,
                        embedding=vector,
                        embedding_model=MODEL,
                        kind="text",
                        content_hash=sha256(content.encode()).digest(),
                    )
                )
        await session.commit()
        return document.id


async def search(
    tenant_id: UUID, assistant_id: UUID, question: str, top_k: int = 20, top_n: int = 5
) -> SearchResult:
    service = RetrievalService(get_session_factory())
    return await service.search(tenant_id, assistant_id, question, top_k=top_k, top_n=top_n)


def texts(result: SearchResult) -> list[str]:
    return [passage.content for passage in result.passages]


async def holds(tenant_id: UUID) -> list[tuple[str, str]]:
    async with get_session_factory()() as session:
        set_tenant(session, tenant_id)
        query = select(CreditReservation.purpose, CreditReservation.status).order_by(
            col(CreditReservation.purpose)
        )
        return [(purpose, status or "") for purpose, status in await session.exec(query)]


async def test_both_searches_contribute_and_a_shared_hit_appears_once(
    openai: OpenAI, voyage: Voyage
) -> None:
    tenant_id, [assistant] = await account("A")
    await add_document(
        tenant_id,
        assistant,
        "guide.pdf",
        (
            "ready",
            [
                ("Parcels travel back free. score:1", NEAR),  # close in meaning only
                ("Refunds take a week. score:3", NEAR),  # both
                ("The refunds desk is shut. score:2", FAR),  # shares a word only
            ],
        ),
    )

    result = await search(tenant_id, assistant, "When are refunds paid?")

    assert texts(result) == [
        "Refunds take a week. score:3",
        "The refunds desk is shut. score:2",
        "Parcels travel back free. score:1",
    ]
    both, words, meaning = result.passages
    assert (both.vector_rank, both.keyword_rank) != (None, None)
    assert both.vector_rank is not None and both.keyword_rank is not None
    assert words.keyword_rank is not None and meaning.keyword_rank is None
    assert (both.title, both.page, both.score) == ("guide.pdf", 2, 3.0)
    assert openai.connections_held[0] <= 1  # at most the keyword search's own


async def test_the_settings_limit_what_is_reranked_and_kept(openai: OpenAI, voyage: Voyage) -> None:
    tenant_id, [assistant] = await account("A")
    chunks = [(f"Passage {i}. score:{i}", NEAR) for i in range(6)]
    await add_document(tenant_id, assistant, "a.pdf", ("ready", chunks))

    result = await search(tenant_id, assistant, "anything", top_k=4, top_n=2)

    assert [len(sent) for sent in voyage.requests] == [4]
    assert len(result.passages) == 2


async def test_only_this_assistants_live_ready_documents_are_searched(
    openai: OpenAI, voyage: Voyage
) -> None:
    tenant_id, [mine, other] = await account("A", "B")
    stranger, [theirs] = await account("C")
    await add_document(tenant_id, mine, "kept.pdf", ("ready", [("returns kept", NEAR)]))
    await add_document(
        tenant_id,
        mine,
        "updating.pdf",
        ("ready", [("returns old", NEAR)]),
        ("processing", [("returns half done", NEAR)]),
    )
    await add_document(
        tenant_id,
        mine,
        "updated.pdf",
        ("ready", [("returns replaced", NEAR)]),
        ("ready", [("returns current", NEAR)]),
    )
    await add_document(tenant_id, mine, "new.pdf", ("failed", [("returns failed", NEAR)]))
    gone = await add_document(tenant_id, mine, "gone.pdf", ("ready", [("returns gone", NEAR)]))
    await add_document(tenant_id, other, "other.pdf", ("ready", [("returns other", NEAR)]))
    await add_document(stranger, theirs, "c.pdf", ("ready", [("returns theirs", NEAR)]))
    async with get_session_factory()() as session:
        set_tenant(session, tenant_id)
        document = await session.get(Document, gone)
        assert document is not None
        document.deleted_at = func.now()  # type: ignore[assignment]
        await session.commit()

    result = await search(tenant_id, mine, "returns", top_n=20)

    assert sorted(texts(result)) == ["returns current", "returns kept", "returns old"]


async def test_asking_for_another_accounts_assistant_finds_nothing(
    openai: OpenAI, voyage: Voyage
) -> None:
    tenant_id, [_] = await account("A")
    stranger, [theirs] = await account("C")
    await add_document(stranger, theirs, "c.pdf", ("ready", [("returns theirs", NEAR)]))

    result = await search(tenant_id, theirs, "returns")

    assert result.passages == [] and openai.calls == 0


async def test_with_no_documents_nothing_is_paid_for(openai: OpenAI, voyage: Voyage) -> None:
    tenant_id, [assistant] = await account("A")

    result = await search(tenant_id, assistant, "anything")

    assert result.passages == [] and result.cost_nanos == 0
    assert openai.calls == 0 and voyage.requests == []
    assert await holds(tenant_id) == []


async def test_both_model_calls_are_held_and_settled(openai: OpenAI, voyage: Voyage) -> None:
    tenant_id, [assistant] = await account("A")
    await add_document(tenant_id, assistant, "a.pdf", ("ready", [("returns", NEAR)]))
    before = (await money(tenant_id))[0]

    result = await search(tenant_id, assistant, "returns")

    assert result.cost_nanos == 10 * 20 + 1000 * 50  # embedding and reranking
    assert before - (await money(tenant_id))[0] == result.cost_nanos
    assert await holds(tenant_id) == [("embedding", "settled"), ("rerank", "settled")]


async def test_without_credit_no_provider_is_called(openai: OpenAI, voyage: Voyage) -> None:
    tenant_id, [assistant] = await account("A", credits=0)
    await add_document(tenant_id, assistant, "a.pdf", ("ready", [("returns", NEAR)]))

    with pytest.raises(InsufficientCreditError):
        await search(tenant_id, assistant, "returns")

    assert openai.calls == 0 and voyage.requests == []


@pytest.mark.parametrize(("status", "held"), [(401, "settled"), (500, "held")])
async def test_a_failing_reranker_is_an_error_not_an_unranked_answer(
    openai: OpenAI, monkeypatch: pytest.MonkeyPatch, status: int, held: str
) -> None:
    use_voyage(monkeypatch, Voyage(status))
    tenant_id, [assistant] = await account("A")
    await add_document(tenant_id, assistant, "a.pdf", ("ready", [("returns", NEAR)]))

    with pytest.raises(ServiceUnavailableError):
        await search(tenant_id, assistant, "returns")

    # Refused outright costs nothing; a server error may be billed, so the hold stays.
    assert ("rerank", held) in await holds(tenant_id)


async def test_a_missing_key_is_said_before_anything_is_paid(
    openai: OpenAI, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "voyage_api_key", None)
    tenant_id, [assistant] = await account("A")
    await add_document(tenant_id, assistant, "a.pdf", ("ready", [("returns", NEAR)]))

    with pytest.raises(ServiceUnavailableError):
        await search(tenant_id, assistant, "returns")

    assert openai.calls == 0


@pytest.mark.parametrize("question", ["?!", "the of and", "a & !b | (c <-> d):*", "'; --"])
async def test_a_question_is_never_read_as_query_syntax(
    openai: OpenAI, voyage: Voyage, question: str
) -> None:
    tenant_id, [assistant] = await account("A")
    await add_document(tenant_id, assistant, "a.pdf", ("ready", [("returns", NEAR)]))

    assert texts(await search(tenant_id, assistant, question)) == ["returns"]


async def test_the_route_uses_the_drafts_settings_and_holds_no_transaction(
    openai: OpenAI, voyage: Voyage
) -> None:
    async with running(await seed_world()) as world:
        base = f"/v1/tenants/{world.tenant_id}/assistants"
        settings = {"retrieval_top_k": 3, "rerank_top_n": 2}
        _, created = await world.call("owner", "POST", base, {"name": "S", "tuning": settings})
        assert isinstance(created, dict)
        assistant = UUID(created["id"])
        chunks = [(f"Passage {i}. score:{i}", NEAR) for i in range(5)]
        await add_document(world.tenant_id, assistant, "a.pdf", ("ready", chunks))
        url = get_settings().migration_database_url
        assert url is not None
        await grant(url.get_secret_value(), world.tenant_id, 10 * CREDIT, "test")
        async with get_session_factory()() as session:
            set_tenant(session, world.tenant_id)
            await CreditService().allocate(session, world.tenant_id, assistant, 5 * CREDIT, "t")

        status, found = await world.call(
            "owner", "POST", f"{base}/{assistant}/search", {"question": "passage"}
        )

        assert status == 200 and isinstance(found, dict)
        assert [len(sent) for sent in voyage.requests] == [3]
        assert len(found["passages"]) == 2 and found["cost_nanos"] > 0
        assert openai.connections_held[0] <= 1
        for bad in ({"question": "  "}, {"question": "x" * 2001}, {"question": "a\x00"}, {}):
            status, _ = await world.call("owner", "POST", f"{base}/{assistant}/search", bad)
            assert status == 422


async def test_a_document_replaced_while_the_question_is_embedded_is_still_found(
    openai: OpenAI, voyage: Voyage
) -> None:
    tenant_id, [assistant] = await account("A")
    document = await add_document(tenant_id, assistant, "a.pdf", ("ready", [("old text", NEAR)]))
    embed = openai.create

    async def replaced_meanwhile(*, model: str, input: list[str]) -> SimpleNamespace:
        async with get_session_factory()() as session:
            set_tenant(session, tenant_id)
            first = (await session.exec(select(DocumentVersion))).one()
            for chunk in await session.exec(select(Chunk)):
                await session.delete(chunk)
            version = DocumentVersion(
                tenant_id=tenant_id,
                assistant_id=assistant,
                document_id=document,
                number=first.number + 1,
                storage_key="k",
                media_type="application/pdf",
                size_bytes=1,
                content_sha256=b"y",
                status="ready",
            )
            session.add(version)
            await session.flush()
            assert version.id is not None
            session.add(
                Chunk(
                    tenant_id=tenant_id,
                    document_version_id=version.id,
                    ordinal=0,
                    content="new text",
                    token_count=1,
                    embedding=NEAR,
                    embedding_model=MODEL,
                    kind="text",
                    content_hash=b"new",
                )
            )
            await session.commit()
        return await embed(model=model, input=input)

    openai.create = replaced_meanwhile  # type: ignore[method-assign]

    assert texts(await search(tenant_id, assistant, "anything")) == ["new text"]


async def test_a_request_that_was_never_sent_costs_nothing(
    openai: OpenAI, voyage: Voyage, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unsendable(request: httpx.Request) -> httpx.Response:
        raise httpx.LocalProtocolError("illegal header value")

    transport = httpx.MockTransport(unsendable)
    monkeypatch.setattr(
        factory, "voyage_client", lambda key: httpx.AsyncClient(transport=transport)
    )
    tenant_id, [assistant] = await account("A")
    await add_document(tenant_id, assistant, "a.pdf", ("ready", [("returns", NEAR)]))

    with pytest.raises(ServiceUnavailableError):
        await search(tenant_id, assistant, "returns")

    assert ("rerank", "settled") in await holds(tenant_id)


async def test_one_reranker_can_be_used_again(openai: OpenAI, voyage: Voyage) -> None:
    tenant_id, [assistant] = await account("A")
    reranker = await factory.metered_reranker(
        get_session_factory(), ledger.Payer(tenant_id, assistant)
    )

    await reranker.rerank("q", ["a"])
    await reranker.rerank("q", ["b"])

    assert await holds(tenant_id) == [("rerank", "settled"), ("rerank", "settled")]


@pytest.mark.parametrize(("refusals", "works"), [(2, True), (3, False)])
async def test_a_rate_limited_reranker_is_asked_again_but_not_for_long(
    openai: OpenAI, voyage: Voyage, monkeypatch: pytest.MonkeyPatch, refusals: int, works: bool
) -> None:
    waited = no_waiting(monkeypatch)
    voyage.rate_limited = refusals
    tenant_id, [assistant] = await account("A")
    await add_document(tenant_id, assistant, "a.pdf", ("ready", [("words", NEAR)]))

    if works:
        assert (await search(tenant_id, assistant, "words")).passages
    else:
        with pytest.raises(ServiceUnavailableError):
            await search(tenant_id, assistant, "words")

    assert waited == [2, 5] and len(voyage.requests) == 3
    # one hold however many times it asked, and a refusal is never charged
    assert await holds(tenant_id) == [("embedding", "settled"), ("rerank", "settled")]
