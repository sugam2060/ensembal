"""Tests never reach a paid or outside service, whatever the developer's settings say."""

import os
from typing import Any

import pytest

from core import tracing
from core.config import Settings

SERVICE_KEYS = (
    "anthropic_api_key",
    "openai_api_key",
    "llama_cloud_api_key",
    "r2_endpoint_url",
    "r2_access_key_id",
    "r2_secret_access_key",
    "r2_bucket",
    "langfuse_public_key",
    "langfuse_secret_key",
)


def without_service_keys(
    cls: type[Settings],
    settings_cls: Any,
    init_settings: Any,
    env_settings: Any,
    dotenv_settings: Any,
    file_secret_settings: Any,
) -> tuple[Any, ...]:
    """The usual sources, minus the keys a developer keeps in .env."""

    def from_file() -> dict[str, Any]:
        values = dotenv_settings()
        return {name: value for name, value in values.items() if name not in SERVICE_KEYS}

    return init_settings, env_settings, from_file, file_secret_settings


# On import, before anything loads the settings.
Settings.settings_customise_sources = classmethod(without_service_keys)  # type: ignore[assignment]
for name in SERVICE_KEYS:
    os.environ.pop(name.upper(), None)


@pytest.fixture(autouse=True)
def no_tracing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tracing, "get_tracer", lambda: None)
