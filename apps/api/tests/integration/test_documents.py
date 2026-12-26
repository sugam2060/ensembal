"""Uploading over HTTP and reading back the chunks."""

from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from tests import pdfs
from tests.integration.api_helpers import World, running, seed_world
from tests.integration.credit_helpers import CREDIT
from tests.integration.test_ingestion import Cloud, run_worker, use

import cli
from billing.operator import grant
from core.config import get_settings
from database.db_engine import get_session_factory, set_tenant
from database.schema import CreditAccount

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("database")]


@pytest.fixture(autouse=True)
def storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(get_settings(), "storage_dir", tmp_path)
    return tmp_path


@pytest.fixture
async def world(database: None) -> AsyncIterator[World]:
    async with running(await seed_world()) as ready:
        yield ready


async def fund(world: World) -> None:
    async with get_session_factory()() as session:
        set_tenant(session, world.tenant_id)
        if await session.get(CreditAccount, world.tenant_id) is None:
            session.add(CreditAccount(tenant_id=world.tenant_id))
            await session.commit()
    url = get_settings().migration_database_url
    assert url is not None
    await grant(url.get_secret_value(), world.tenant_id, 10 * CREDIT, "test")
    await cli.main(["allocate", str(world.tenant_id), str(world.first), "5"])


async def test_an_uploaded_pdf_is_processed_and_its_chunks_can_be_read(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    await fund(world)
    use(Cloud(), monkeypatch)
    url = f"/v1/tenants/{world.tenant_id}/assistants/{world.first}/documents"
    upload = {"file": (r"C:\folder\guide.pdf", pdfs.pages(1), "application/pdf")}

    sent = await world.client.post(url, files=upload, headers={"x-test-user": "editor"})
    assert sent.status_code == 202 and sent.json() == {"version": 1, "queued": True}
    await run_worker()

    _, listed = await world.call("viewer", "GET", url)
    assert isinstance(listed, list)
    [document] = listed
    assert (document["title"], document["status"], document["chunks"]) == ("guide.pdf", "ready", 3)

    _, page = await world.call("viewer", "GET", f"{url}/{document['id']}/chunks?offset=1&limit=1")
    assert isinstance(page, dict) and page["total"] == 3
    assert [(c["ordinal"], c["kind"]) for c in page["items"]] == [(1, "table")]

    # The same document id through another assistant of the account finds nothing.
    other = url.replace(str(world.first), str(world.second))
    status, _ = await world.call("owner", "GET", f"{other}/{document['id']}/chunks")
    assert status == 404


async def test_a_viewer_cannot_upload_and_a_bad_file_is_refused(world: World) -> None:
    await fund(world)
    url = f"/v1/tenants/{world.tenant_id}/assistants/{world.first}/documents"

    refused = await world.client.post(
        url, files={"file": ("a.pdf", pdfs.pages(1))}, headers={"x-test-user": "viewer"}
    )
    bad = await world.client.post(
        url, files={"file": ("a.pdf", b"hello")}, headers={"x-test-user": "editor"}
    )

    assert refused.status_code == 403
    assert bad.status_code == 422 and "PDF" in bad.json()["detail"]
