"""Files by a key we generate: in Cloudflare R2, or on local disk without its settings.

Both are blocking: call them through `asyncio.to_thread`.
"""

import logging
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol
from uuid import uuid4

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from core.config import Settings
from core.errors import StorageUnavailableError

logger = logging.getLogger(__name__)


class Storage(Protocol):
    def put(self, key: str, data: bytes) -> None: ...

    def get(self, key: str) -> bytes: ...

    def exists(self, key: str) -> bool: ...

    def delete(self, key: str) -> None:
        """Nothing to delete is not an error."""
        ...

    def delete_folder(self, folder: str) -> None:
        """Every file under it. Nothing to delete is not an error."""
        ...


class LocalStorage:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError("key leaves the storage folder")
        return path

    def put(self, key: str, data: bytes) -> None:
        path = self.path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        # Whole or absent: a crash or a full disk must not leave half a file behind.
        partial = path.with_name(f"{path.name}.{uuid4().hex[:8]}.tmp")
        try:
            partial.write_bytes(data)
            partial.replace(path)
        finally:
            partial.unlink(missing_ok=True)

    def get(self, key: str) -> bytes:
        return self.path(key).read_bytes()

    def exists(self, key: str) -> bool:
        return self.path(key).is_file()

    def delete(self, key: str) -> None:
        self.path(key).unlink(missing_ok=True)

    def delete_folder(self, folder: str) -> None:
        path = self.path(folder)
        if path == self.root:
            raise ValueError("refusing to delete the whole store")
        if path.is_dir():
            shutil.rmtree(path)


class R2Storage:
    """A private bucket through the S3 API. An object is written whole or not at all."""

    def __init__(self, client: Any, bucket: str) -> None:
        self.client = client
        self.bucket = bucket

    def put(self, key: str, data: bytes) -> None:
        with _available():
            self.client.put_object(Bucket=self.bucket, Key=key, Body=data)

    def get(self, key: str) -> bytes:
        with _available():
            body: bytes = self.client.get_object(Bucket=self.bucket, Key=key)["Body"].read()
        return body

    def exists(self, key: str) -> bool:
        with _available():
            try:
                self.client.head_object(Bucket=self.bucket, Key=key)
            except ClientError as error:
                if error.response.get("ResponseMetadata", {}).get("HTTPStatusCode") == 404:
                    return False
                raise
        return True

    def delete(self, key: str) -> None:
        with _available():
            self.client.delete_object(Bucket=self.bucket, Key=key)

    def delete_folder(self, folder: str) -> None:
        if not folder.strip("/."):
            raise ValueError("refusing to delete the whole store")
        with _available():
            # Ask again from the start: what was listed is gone by then.
            while True:
                listed = self.client.list_objects_v2(Bucket=self.bucket, Prefix=f"{folder}/")
                found = [item["Key"] for item in listed.get("Contents", [])]
                for key in found:
                    self.client.delete_object(Bucket=self.bucket, Key=key)
                if not found:
                    return


@contextmanager
def _available() -> Iterator[None]:
    try:
        yield
    except (BotoCoreError, ClientError) as error:
        logger.warning("file storage failed: %s", type(error).__name__)
        raise StorageUnavailableError("file storage is unavailable, try again") from error


@lru_cache
def _r2_client(endpoint: str, key_id: str, secret: str) -> Any:
    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=key_id,
        aws_secret_access_key=secret,
        region_name="auto",
        config=Config(connect_timeout=10, read_timeout=60, retries={"max_attempts": 3}),
    )


def get_storage(settings: Settings) -> Storage:
    if not settings.r2_bucket:
        return LocalStorage(settings.storage_dir)
    # The settings refuse a bucket without the rest.
    assert settings.r2_endpoint_url and settings.r2_access_key_id and settings.r2_secret_access_key
    client = _r2_client(
        settings.r2_endpoint_url,
        settings.r2_access_key_id.get_secret_value(),
        settings.r2_secret_access_key.get_secret_value(),
    )
    return R2Storage(client, settings.r2_bucket)
