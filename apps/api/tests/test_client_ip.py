import pytest
from starlette.requests import Request

from core.config import get_settings
from widget.dependencies import client_ip


def request(headers: dict[str, str]) -> Request:
    raw = [(name.encode(), value.encode()) for name, value in headers.items()]
    return Request({"type": "http", "headers": raw, "client": ("10.0.0.1", 1234)})


@pytest.fixture(autouse=True)
def fresh_settings() -> None:
    get_settings.cache_clear()


def test_without_a_named_header_a_forwarded_address_is_not_believed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CLIENT_IP_HEADER", "")

    assert client_ip(request({"x-forwarded-for": "203.0.113.7"})) == "10.0.0.1"


def test_the_header_the_proxy_overwrites_names_the_visitor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CLIENT_IP_HEADER", "True-Client-IP")

    assert client_ip(request({"true-client-ip": "203.0.113.7"})) == "203.0.113.7"
    assert client_ip(request({})) == "10.0.0.1"
