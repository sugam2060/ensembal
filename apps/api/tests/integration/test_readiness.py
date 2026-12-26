from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from core.config import get_settings
from database.db_engine import get_engine, get_session_factory
from main import app


def test_ready_when_the_database_answers(test_database: None) -> None:
    get_session_factory.cache_clear()
    get_engine.cache_clear()
    with TestClient(app) as client:  # runs the lifespan, which disposes the engine
        response = client.get("/health/ready")

    assert response.status_code == 200


@pytest.fixture
def unreachable_database(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@127.0.0.1:1/none")
    for cache in (get_settings, get_session_factory, get_engine):
        cache.cache_clear()
    yield
    for cache in (get_settings, get_session_factory, get_engine):
        cache.cache_clear()


def test_not_ready_when_the_database_is_down(unreachable_database: None) -> None:
    with TestClient(app) as client:
        response = client.get("/health/ready")

    assert response.status_code == 503
