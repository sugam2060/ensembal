from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from core.limits import MAX_BODY_BYTES
from main import app

pytestmark = pytest.mark.anyio

URL = "/v1/tenants/00000000-0000-0000-0000-000000000000/assistants/x/documents"


async def test_a_body_over_the_limit_is_refused_before_it_is_read() -> None:
    async def endless() -> AsyncIterator[bytes]:
        yield b'--x\r\nContent-Disposition: form-data; name="file"; filename="a.pdf"\r\n\r\n'
        for _ in range(MAX_BODY_BYTES // (1024 * 1024) + 1):
            yield b"0" * (1024 * 1024)

    form = {"content-type": "multipart/form-data; boundary=x"}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        declared = await client.post(URL, content=b"0" * (MAX_BODY_BYTES + 1), headers=form)
        streamed = await client.post(URL, content=endless(), headers=form)

    assert (declared.status_code, streamed.status_code) == (413, 413)
