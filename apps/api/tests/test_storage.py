import io
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from botocore.exceptions import ClientError
from pydantic import ValidationError

from core.config import Settings
from core.errors import StorageUnavailableError
from core.storage import LocalStorage, R2Storage, Storage
from ingestion.keys import original_key, parsed_folder


def refused(status: int) -> ClientError:
    return ClientError({"ResponseMetadata": {"HTTPStatusCode": status}}, "operation")


class Bucket:
    """Stands in for the S3 client."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.status = 0  # set to make every call fail

    def _check(self) -> None:
        if self.status:
            raise refused(self.status)

    def put_object(self, *, Bucket: str, Key: str, Body: bytes) -> None:
        self._check()
        self.objects[Key] = Body

    def get_object(self, *, Bucket: str, Key: str) -> dict[str, Any]:
        self._check()
        return {"Body": io.BytesIO(self.objects[Key])}

    def head_object(self, *, Bucket: str, Key: str) -> None:
        self._check()
        if Key not in self.objects:
            raise refused(404)

    def delete_object(self, *, Bucket: str, Key: str) -> None:
        self._check()
        self.objects.pop(Key, None)

    def list_objects_v2(self, *, Bucket: str, Prefix: str) -> dict[str, Any]:
        self._check()
        found = [key for key in self.objects if key.startswith(Prefix)][:2]  # a page at a time
        return {"Contents": [{"Key": key} for key in found]}


@pytest.mark.parametrize("kind", ["local", "r2"])
def test_both_stores_behave_the_same(kind: str, tmp_path: Path) -> None:
    storage: Storage = LocalStorage(tmp_path) if kind == "local" else R2Storage(Bucket(), "b")

    assert not storage.exists("a/b.txt")
    storage.put("a/b.txt", b"one")
    storage.put("a/b.txt", b"two")
    assert storage.exists("a/b.txt") and storage.get("a/b.txt") == b"two"
    storage.delete("a/b.txt")
    storage.delete("a/b.txt")
    assert not storage.exists("a/b.txt")

    for name in ("v1/a", "v1/parsed/b", "v1/parsed/c", "v10/kept"):
        storage.put(name, b"x")
    storage.delete_folder("v1")
    storage.delete_folder("v1")
    assert not storage.exists("v1/parsed/c") and storage.exists("v10/kept")
    with pytest.raises(ValueError, match="whole store"):
        storage.delete_folder("")


def test_a_bucket_that_refuses_is_unavailable_not_empty() -> None:
    bucket = Bucket()
    bucket.status = 403
    storage = R2Storage(bucket, "b")

    with pytest.raises(StorageUnavailableError):
        storage.exists("a")
    with pytest.raises(StorageUnavailableError):
        storage.put("a", b"x")


def test_part_of_the_bucket_settings_is_refused() -> None:
    with pytest.raises(ValidationError, match="or none"):
        Settings(r2_bucket="files")


ONE, TWO, DOC = UUID(int=1 << 96), UUID(int=2 << 96), UUID(int=3 << 96)


def key(account: str, assistant: str, title: str) -> str:
    return original_key("ensemble", (account, ONE), (assistant, TWO), title, DOC, 2)


def test_keys_read_as_names_and_cannot_collide_or_escape() -> None:
    assert key("Acme Support", "Returns help", "doc.pdf") == (
        "ensemble/acme-support-00000001/returns-help-00000002/doc.pdf-00000003/v2/original.pdf"
    )
    assert "/My-Guide.pdf-00000003/" in key("A", "B", "My Guide.pdf")
    nasty = key("../..", "a/b\\c", "..")
    assert ".." not in nasty.split("/") and len(nasty.split("/")) == 6
    assert len(key("x" * 200, "y" * 200, "z" * 300)) < 170
    assert parsed_folder("ensemble/a/b/c/v1/original.pdf") == "ensemble/a/b/c/v1/parsed"
