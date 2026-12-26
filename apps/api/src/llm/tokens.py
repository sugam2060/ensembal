"""An upper bound on a request's size before it is sent, and the usage afterwards."""

import json
from collections.abc import Sequence
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage

from billing.money import Usage

IMAGE_TOKENS = 5_000  # above what either provider bills for one image
MESSAGE_TOKENS = 20  # role and framing
REQUEST_TOKENS = 1_000  # whatever the provider adds, such as its tool-use prompt


def _size(value: Any) -> int:
    """A token is never shorter than one byte, so bytes bound tokens."""
    if isinstance(value, str):
        return len(value.encode())
    return len(json.dumps(value, ensure_ascii=False, default=str).encode())


def input_bound(messages: Sequence[BaseMessage], tools: Sequence[dict[str, Any]]) -> int:
    total = REQUEST_TOKENS + sum(_size(tool) for tool in tools)
    for message in messages:
        total += MESSAGE_TOKENS
        blocks = [message.content] if isinstance(message.content, str) else message.content
        for block in blocks:
            if isinstance(block, dict) and block.get("type") in ("image", "image_url"):
                total += IMAGE_TOKENS  # its base64 text is not what gets billed
            else:
                total += _size(block)
        if isinstance(message, AIMessage) and message.tool_calls:
            total += _size(message.tool_calls)
    return total


def usage_of(message: AIMessage) -> Usage | None:
    reported = message.usage_metadata
    if reported is None:
        return None
    details: dict[str, int] = dict(reported.get("input_token_details") or {})  # type: ignore[arg-type]
    # Anthropic reports writes under one key, or split by how long they are kept.
    written = sum(
        details.get(key) or 0
        for key in ("cache_creation", "ephemeral_5m_input_tokens", "ephemeral_1h_input_tokens")
    )
    return Usage(
        input=reported["input_tokens"],
        output=reported["output_tokens"],
        cached=details.get("cache_read") or 0,
        cache_write=written,
    )
