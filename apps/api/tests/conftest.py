"""Tests never send traces, whatever the developer's settings say."""

import pytest

from core import tracing


@pytest.fixture(autouse=True)
def no_tracing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tracing, "get_tracer", lambda: None)
