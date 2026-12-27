"""Fetching the dashboard's signing keys, through a host that filters clients by name."""

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from auth.tokens import get_jwks_client
from core.config import get_settings

KEY = {
    "kty": "OKP",
    "crv": "Ed25519",
    "kid": "one",
    "alg": "EdDSA",
    "x": "11qYAYKxCrfVS_7TyWQHOg7hcvPapiMlrwIaaPcHURo",
}


class RefusesPythonsDefaultName(BaseHTTPRequestHandler):
    """As Render's front door does: 403 to "Python-urllib"."""

    def do_GET(self) -> None:
        if self.headers.get("User-Agent", "").startswith("Python-urllib"):
            self.send_error(403)
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"keys": [KEY]}).encode())

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture
def jwks_url(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), RefusesPythonsDefaultName)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("AUTH_JWKS_URL", f"http://127.0.0.1:{server.server_port}/jwks")
    get_settings.cache_clear()
    get_jwks_client.cache_clear()
    yield
    server.shutdown()
    get_settings.cache_clear()
    get_jwks_client.cache_clear()


def test_the_keys_are_fetched_under_our_own_name(jwks_url: None) -> None:
    assert [key.key_id for key in get_jwks_client().get_signing_keys()] == ["one"]
