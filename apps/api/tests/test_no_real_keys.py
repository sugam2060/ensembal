from tests.conftest import SERVICE_KEYS

from core.config import Settings


def test_tests_cannot_see_the_developers_service_keys() -> None:
    settings = Settings()

    assert [name for name in SERVICE_KEYS if getattr(settings, name) is not None] == []
