"""JWT checks, with a locally generated key standing in for Better Auth."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from auth import tokens
from auth.dependencies import get_current_user
from core.config import get_settings
from core.errors import ForbiddenError

KEY = Ed25519PrivateKey.generate()


@pytest.fixture(autouse=True)
def local_keys(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    signing_key = SimpleNamespace(key=KEY.public_key())
    client = SimpleNamespace(get_signing_key_from_jwt=lambda token: signing_key)
    monkeypatch.setattr(tokens, "get_jwks_client", lambda: client)
    yield


def token(key: Ed25519PrivateKey = KEY, **changes: Any) -> HTTPAuthorizationCredentials:
    settings = get_settings()
    claims: dict[str, Any] = {
        "sub": "user-1",
        "email": "Ada@Acme.test",
        "email_verified": True,
        "name": "Ada",
        "iss": settings.auth_issuer,
        "aud": settings.auth_audience,
        "exp": datetime.now(UTC) + timedelta(minutes=5),
        **changes,
    }
    claims = {k: v for k, v in claims.items() if v is not None}
    encoded = jwt.encode(claims, key, algorithm="EdDSA")
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=encoded)


def test_a_good_token_gives_the_user() -> None:
    user = get_current_user(token())

    assert (user.id, user.email, user.name) == ("user-1", "ada@acme.test", "Ada")


@pytest.mark.parametrize(
    "credentials",
    [
        None,
        token(exp=datetime.now(UTC) - timedelta(seconds=1)),
        token(aud="http://elsewhere"),
        token(iss="http://elsewhere"),
        token(key=Ed25519PrivateKey.generate()),
        token(sub=None),
        token(exp=None),
        token(email=None),
        HTTPAuthorizationCredentials(scheme="Bearer", credentials="not-a-token"),
    ],
    ids=[
        "none",
        "expired",
        "audience",
        "issuer",
        "wrong-key",
        "no-sub",
        "no-exp",
        "no-email",
        "garbage",
    ],
)
def test_a_bad_token_is_rejected(credentials: HTTPAuthorizationCredentials | None) -> None:
    with pytest.raises(HTTPException) as raised:
        get_current_user(credentials)

    assert raised.value.status_code == 401


def test_an_unverified_email_is_refused() -> None:
    with pytest.raises(ForbiddenError):
        get_current_user(token(email_verified=False))
