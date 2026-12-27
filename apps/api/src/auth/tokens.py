"""Verify the JWT that Better Auth issued. The API never sees passwords."""

from functools import lru_cache
from typing import Any

import jwt

from core.config import get_settings


@lru_cache
def get_jwks_client() -> jwt.PyJWKClient:
    # Only the key set is cached (5 minutes). cache_keys=True would cache single keys
    # with no expiry, so a key removed from the JWKS would stay trusted.
    # Named, because hosts' front doors (Render's) refuse Python's default name with a 403.
    settings = get_settings()
    return jwt.PyJWKClient(settings.auth_jwks_url, headers={"User-Agent": settings.app_name})


def decode_token(token: str) -> dict[str, Any]:
    """Raises jwt.PyJWTError unless signature, issuer, audience and expiry all hold."""
    settings = get_settings()
    key = get_jwks_client().get_signing_key_from_jwt(token)
    claims: dict[str, Any] = jwt.decode(
        token,
        key.key,
        algorithms=["EdDSA"],  # fixed here, never taken from the token
        issuer=settings.auth_issuer,
        audience=settings.auth_audience,
        options={"require": ["exp", "sub", "iss", "aud"]},
    )
    return claims
