"""Langfuse, when its keys are set. Without them, nothing is traced."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from langfuse import Langfuse

from core.config import get_settings

logger = logging.getLogger(__name__)


@lru_cache
def get_tracer() -> Langfuse | None:
    settings = get_settings()
    if settings.langfuse_public_key is None or settings.langfuse_secret_key is None:
        return None
    return Langfuse(
        public_key=settings.langfuse_public_key,
        secret_key=settings.langfuse_secret_key.get_secret_value(),
        base_url=settings.langfuse_base_url,
    )


def flush_traces() -> None:
    """Traces are sent in the background: send the rest before the process ends."""
    with never_fail():
        if tracer := get_tracer():
            tracer.flush()


@contextmanager
def never_fail() -> Iterator[None]:
    """Tracing is extra: its failure must not break a paid call or a shutdown."""
    try:
        yield
    except Exception as error:
        logger.warning("tracing failed: %s", type(error).__name__)
