"""One JSON object per log line, with the request id and no message content from errors."""

import json
import logging

from fastapi.testclient import TestClient

from core.logs import JsonFormatter, request_id
from main import app


def formatted(record: logging.LogRecord) -> dict[str, str]:
    return json.loads(JsonFormatter().format(record))  # type: ignore[no-any-return]


def test_an_error_is_logged_without_what_it_says() -> None:
    try:
        raise ValueError("the visitor wrote: my card is 4111")
    except ValueError:
        record = logging.getLogger("x").makeRecord(
            "x", logging.ERROR, __file__, 1, "call failed", (), __import__("sys").exc_info()
        )

    line = formatted(record)

    assert line["error"] == "ValueError" and line["message"] == "call failed"
    assert "4111" not in json.dumps(line)


def test_every_response_carries_a_request_id() -> None:
    client = TestClient(app)

    given = client.get("/health", headers={"x-request-id": "abc-123"})
    made = client.get("/health", headers={"x-request-id": "bad id\twith spaces"})

    assert given.headers["x-request-id"] == "abc-123"
    assert made.headers["x-request-id"] not in ("", "bad id\twith spaces")
    assert request_id.get() is None


def test_the_access_line_names_the_route_not_the_path(caplog: object) -> None:
    import pytest

    assert isinstance(caplog, pytest.LogCaptureFixture)
    caplog.set_level(logging.INFO, logger="access")

    TestClient(app).get("/v1/tenants/0d9c6a3e-0000-4000-8000-000000000000")

    line = caplog.records[-1].getMessage()
    assert "/v1/tenants/{tenant_id}" in line and "0d9c6a3e" not in line
