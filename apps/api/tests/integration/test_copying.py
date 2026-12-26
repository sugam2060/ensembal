"""Local files into a bucket, after which processing carries on from there."""

from pathlib import Path

import pytest
from tests import pdfs
from tests.integration.test_ingestion import (
    Cloud,
    Embeddings,
    chunks,
    funded,
    register,
    run_worker,
    use,
    version,
)
from tests.test_storage import Bucket

import cli
from core.config import get_settings
from core.storage import LocalStorage, R2Storage
from database.db_engine import get_session_factory, set_tenant
from database.schema import DocumentVersion
from ingestion.copying import copy_files

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("database")]


@pytest.fixture(autouse=True)
def storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(get_settings(), "storage_dir", tmp_path)
    return tmp_path


async def test_files_are_copied_under_readable_keys_and_the_database_follows(
    storage: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tenant_id, assistant = await funded()
    use(Cloud(), monkeypatch, Embeddings())
    done = await register(storage, tenant_id, assistant, pdfs.pages(1))
    await run_worker()
    # As it was before names were in keys: <account>/<version>/...
    old = f"{tenant_id}/{done.version_id}"
    key = (await version(tenant_id, done.version_id)).storage_key
    assert key
    (storage / str(tenant_id)).mkdir()
    (storage / key).parent.rename(storage / old)
    async with get_session_factory()() as session:
        set_tenant(session, tenant_id)
        row = await session.get(DocumentVersion, done.version_id)
        assert row is not None
        row.storage_key = f"{old}/original.pdf"
        await session.commit()

    bucket = Bucket()
    source, target = LocalStorage(storage), R2Storage(bucket, "b")
    sessions = get_session_factory()
    [first] = await copy_files(sessions, tenant_id, source, target, "ensemble")
    [second] = await copy_files(sessions, tenant_id, source, target, "ensemble")

    moved = (await version(tenant_id, done.version_id)).storage_key
    assert moved == key and first.outcome == f"copied to {key}"
    assert second.outcome == "no local file, nothing to copy"
    folder = key.removesuffix("original.pdf")
    assert {key, f"{folder}parsed/parsed.json", f"{folder}parsed/figure-1.png"} <= set(
        bucket.objects
    )
    assert (await chunks(tenant_id, done.version_id))[2].image_key == f"{folder}parsed/figure-1.png"
    assert (storage / old / "original.pdf").is_file()  # copied, not moved


async def test_the_command_refuses_without_a_bucket() -> None:
    tenant_id, _ = await funded()

    with pytest.raises(SystemExit, match="R2_"):
        await cli.main(["copy-to-bucket", str(tenant_id)])
