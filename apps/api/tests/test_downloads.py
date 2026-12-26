"""Fetching figure crops from the parser's links."""

import logging
from types import SimpleNamespace

import httpx
import pytest

from core.logs import setup_logging
from llm import parsing

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def test_bad_figures_are_left_out_and_no_link_is_logged(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        if "gone" in request.url.path:
            return httpx.Response(403)
        size = 20 if "big" in request.url.path else 3
        return httpx.Response(200, content=b"x" * size)

    client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **_: client(transport=httpx.MockTransport(answer))
    )
    monkeypatch.setattr(parsing, "MAX_FIGURE_BYTES", 10)
    images = [
        SimpleNamespace(
            filename=name, label="image", presigned_url=f"https://files.test/{name}?key=SECRET"
        )
        for name in ("good", "big", "gone")
    ]
    result = SimpleNamespace(images_content_metadata=SimpleNamespace(images=images))
    parser = parsing.MeteredParser.__new__(parsing.MeteredParser)
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    setup_logging()
    root.addHandler(caplog.handler)
    try:
        figures = await parser._download(result)  # type: ignore[arg-type]
    finally:
        root.handlers, root.level = handlers, level

    assert figures == {"good": b"xxx"}
    assert "2 figures were left out" in caplog.text
    assert "SECRET" not in caplog.text
