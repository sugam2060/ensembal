"""Builds a metered chat model from the catalogue. The only way to get one."""

from collections.abc import Sequence
from typing import Any
from uuid import UUID

import httpx
from langchain_anthropic import ChatAnthropic
from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI
from llama_cloud import AsyncLlamaCloud
from openai import AsyncOpenAI
from pydantic import SecretStr
from sqlmodel.ext.asyncio.session import AsyncSession

from billing import ledger
from catalogue.service import CatalogueService
from core.config import get_settings
from core.errors import ServiceUnavailableError
from ingestion.schemas import ParseError
from llm.embeddings import MeteredEmbedder
from llm.metered import MeteredChat
from llm.parsing import MeteredParser
from llm.rerank import QUICK, MeteredReranker

TIMEOUT_SECONDS = 120


def _key(value: SecretStr | None, name: str) -> SecretStr:
    if value is None:
        raise RuntimeError(f"{name} is not set")
    return value


def chat_client(provider: str, model_id: str, *, max_output: int, effort: str) -> BaseChatModel:
    settings = get_settings()
    options: dict[str, Any] = {
        "model": model_id,
        "reasoning_effort": effort,
        "max_tokens": max_output,  # includes thinking
        "timeout": TIMEOUT_SECONDS,
        "max_retries": 0,  # one hold pays for one attempt
    }
    if provider == "anthropic":
        key = _key(settings.anthropic_api_key, "ANTHROPIC_API_KEY")
        return ChatAnthropic(api_key=key, **options)
    if provider == "openai":
        key = _key(settings.openai_api_key, "OPENAI_API_KEY")
        return ChatOpenAI(api_key=key, use_responses_api=True, stream_usage=True, **options)
    raise ValueError(f"no chat client for {provider}")


async def check_chat_key(session: AsyncSession, model_id: str) -> None:
    """Before anything is paid: work is wasted if no model can finish it."""
    provider, _ = await CatalogueService().chat_price(session, model_id)
    settings = get_settings()
    keys = {"anthropic": settings.anthropic_api_key, "openai": settings.openai_api_key}
    if keys.get(provider) is None:
        raise ServiceUnavailableError(f"this server has no key for {provider} models")


async def require_chat_key(sessions: ledger.Sessions, model_id: str) -> None:
    async with sessions() as session:
        await check_chat_key(session, model_id)


async def metered_chat(
    sessions: ledger.Sessions,
    payer: ledger.Payer,
    model_id: str,
    *,
    purpose: str,
    max_output: int,
    effort: str,
    from_widget: bool = False,
    tools: Sequence[Any] = (),
    trace_text: bool = False,
) -> MeteredChat:
    async with sessions() as session:
        provider, price = await CatalogueService().chat_price(session, model_id)
    return MeteredChat(
        model=chat_client(provider, model_id, max_output=max_output, effort=effort),
        sessions=sessions,
        payer=payer,
        model_id=model_id,
        price=price,
        max_output=max_output,
        purpose=purpose,
        from_widget=from_widget,
        markup_percent=get_settings().credit_markup_percent,
        tools=tools,
        trace_text=trace_text,
    )


def metered_parser(sessions: ledger.Sessions, tenant_id: UUID, assistant_id: UUID) -> MeteredParser:
    settings = get_settings()
    if settings.llama_cloud_api_key is None:
        raise ParseError("not_configured")
    return MeteredParser(
        client=AsyncLlamaCloud(
            api_key=settings.llama_cloud_api_key.get_secret_value(),
            base_url=settings.llama_cloud_base_url,
            max_retries=0,  # a repeated upload would be a second bill
        ),
        sessions=sessions,
        payer=ledger.Payer(tenant_id, assistant_id),
        nanos_per_page=settings.parse_nanos_per_page,
        version=settings.llama_parse_version,
        timeout=settings.parse_timeout_seconds,
        markup_percent=settings.credit_markup_percent,
    )


async def metered_embedder(
    sessions: ledger.Sessions, payer: ledger.Payer, *, from_widget: bool = False
) -> MeteredEmbedder:
    settings = get_settings()
    async with sessions() as session:
        price = await CatalogueService().embedding_price(session, settings.embedding_model)
    key = _key(settings.openai_api_key, "OPENAI_API_KEY")
    return MeteredEmbedder(
        client=AsyncOpenAI(api_key=key.get_secret_value(), timeout=TIMEOUT_SECONDS, max_retries=0),
        sessions=sessions,
        payer=payer,
        model_id=settings.embedding_model,
        price=price,
        markup_percent=settings.credit_markup_percent,
        from_widget=from_widget,
    )


def voyage_client(key: SecretStr) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        headers={"Authorization": f"Bearer {key.get_secret_value().strip()}"},
        timeout=TIMEOUT_SECONDS,
    )


def require_search_keys() -> None:
    """Both, before either is paid: an embedding is no use if nothing can rank."""
    settings = get_settings()
    if settings.openai_api_key is None or settings.voyage_api_key is None:
        raise ServiceUnavailableError("search is not set up on this server")


async def metered_reranker(
    sessions: ledger.Sessions,
    payer: ledger.Payer,
    *,
    waits: Sequence[int] = QUICK,
    from_widget: bool = False,
) -> MeteredReranker:
    settings = get_settings()
    async with sessions() as session:
        price = await CatalogueService().rerank_price(session, settings.rerank_model)
    key = _key(settings.voyage_api_key, "VOYAGE_API_KEY")
    return MeteredReranker(
        new_client=lambda: voyage_client(key),
        sessions=sessions,
        payer=payer,
        model_id=settings.rerank_model,
        price=price,
        markup_percent=settings.credit_markup_percent,
        waits=waits,
        from_widget=from_widget,
    )
