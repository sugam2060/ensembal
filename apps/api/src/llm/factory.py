"""Builds a metered chat model from the catalogue. The only way to get one."""

from collections.abc import Sequence
from typing import Any

from langchain_anthropic import ChatAnthropic
from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from billing import ledger
from catalogue.service import CatalogueService
from core.config import get_settings
from llm.metered import MeteredChat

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
        return ChatOpenAI(api_key=key, use_responses_api=True, **options)
    raise ValueError(f"no chat client for {provider}")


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
