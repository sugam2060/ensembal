"""One Langfuse generation per paid call.

Text is sent only when the caller asks, for tests and eval runs. A visitor's call
never carries it. Everything else is ids, tokens and cost.
"""

from collections.abc import Sequence
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage

from billing.ledger import Payer
from billing.money import Usage
from core import tracing
from core.logs import request_id


class CallTrace:
    def __init__(
        self,
        *,
        purpose: str,
        model: str,
        messages: Sequence[BaseMessage],
        with_text: bool,
        metadata: dict[str, Any],
    ) -> None:
        self.with_text = with_text
        self.generation = None
        with tracing.never_fail():
            if not (tracer := tracing.get_tracer()):
                return
            self.generation = tracer.start_observation(
                name=purpose,
                as_type="generation",
                model=model,
                input=[{"role": m.type, "content": m.content} for m in messages]
                if with_text
                else None,
                metadata={**metadata, "request_id": request_id.get()},
            )

    def succeeded(self, reply: AIMessage, usage: Usage | None, cost_nanos: int | None) -> None:
        with tracing.never_fail():
            self._succeeded(reply, usage, cost_nanos)

    def _succeeded(self, reply: AIMessage, usage: Usage | None, cost_nanos: int | None) -> None:
        if self.generation is None:
            return
        tokens = None
        if usage is not None:
            tokens = {
                # Each token counted once: Langfuse adds these up.
                "input": max(usage.input - usage.cached - usage.cache_write, 0),
                "cache_read_input_tokens": usage.cached,
                "cache_creation_input_tokens": usage.cache_write,
                "output": usage.output,
            }
        self.generation.update(
            output=reply.content if self.with_text else None,
            usage_details=tokens,
            cost_details=None if cost_nanos is None else {"total": cost_nanos / 1e9},
        )
        self.generation.end()

    def failed(self, error: BaseException) -> None:
        with tracing.never_fail():
            if self.generation is None:
                return
            # The type only: a provider's error message can repeat the request.
            self.generation.update(level="ERROR", status_message=type(error).__name__)
            self.generation.end()


def trace_usage(
    name: str,
    model: str,
    units: int,
    cost_nanos: int | None,
    payer: Payer,
    error: Exception | None = None,
) -> None:
    """A parse or an embedding in Langfuse: how much and what it cost, never the content."""
    with tracing.never_fail():
        if not (tracer := tracing.get_tracer()):
            return
        generation = tracer.start_observation(
            as_type="generation",
            name=name,
            model=model,
            metadata={
                "tenant_id": str(payer.tenant_id),
                "assistant_id": str(payer.assistant_id),
                "units": units,
            },
        )
        if error is not None:
            generation.update(level="ERROR", status_message=type(error).__name__)
        elif cost_nanos is not None:
            generation.update(cost_details={"total": cost_nanos / 1e9})
        generation.end()
