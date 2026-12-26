"""A chat model that cannot be called without paying: hold, call, settle."""

import asyncio
import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

import httpx
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage
from langchain_core.utils.function_calling import convert_to_openai_tool

from billing import ledger
from billing.money import Price, hold_amount
from llm.tokens import input_bound, usage_of
from llm.trace import CallTrace

logger = logging.getLogger(__name__)

DRAIN_SECONDS = 130  # a little over the provider timeout

_running: set[asyncio.Task[AIMessage]] = set()  # keeps shielded calls alive


def _finished(task: asyncio.Task[AIMessage]) -> None:
    _running.discard(task)
    # If the caller has gone, nobody else reads the error, and asyncio would log its
    # message, which can repeat the request.
    if not task.cancelled() and (error := task.exception()) is not None:
        logger.info("model call failed: %s", type(error).__name__)


def never_billed(error: Exception) -> bool:
    """The provider refused the request, or it never got there. Anything else may be billed."""
    status = getattr(error, "status_code", None)
    if isinstance(status, int):
        return 400 <= status < 500
    return isinstance(error.__cause__, httpx.ConnectError | httpx.ConnectTimeout)


async def drain() -> None:
    """On shutdown, let running calls finish and settle at their real cost."""
    if _running:
        await asyncio.wait(set(_running), timeout=DRAIN_SECONDS)


async def _streamed(
    model: Any, messages: Sequence[BaseMessage], on_text: Callable[[str], None]
) -> Any:
    """The whole reply, as `ainvoke` gives it, after passing its text on piece by piece."""
    reply: AIMessageChunk | None = None
    async for chunk in model.astream(list(messages)):
        reply = chunk if reply is None else reply + chunk
        if chunk.text:
            on_text(str(chunk.text))
    if reply is None:
        raise ValueError("the model sent nothing")
    return reply


@dataclass
class MeteredChat:
    model: BaseChatModel
    sessions: ledger.Sessions
    payer: ledger.Payer
    model_id: str
    price: Price
    max_output: int
    purpose: str
    from_widget: bool = False
    markup_percent: int = 100
    tools: Sequence[Any] = field(default_factory=tuple)
    trace_text: bool = False  # for tests and eval runs only
    spent_nanos: int = 0  # settled by this instance

    async def invoke(
        self,
        messages: Sequence[BaseMessage],
        on_text: Callable[[str], None] | None = None,
    ) -> AIMessage:
        """Refused before the provider is reached if the assistant cannot afford it.

        A caller that goes away does not stop the call: it finishes and is charged.
        With `on_text` the reply is streamed to it as it is written; it must not block.
        """
        task = asyncio.create_task(self._metered(messages, on_text))
        _running.add(task)
        task.add_done_callback(_finished)
        return await asyncio.shield(task)

    async def _metered(
        self, messages: Sequence[BaseMessage], on_text: Callable[[str], None] | None
    ) -> AIMessage:
        bound = input_bound(messages, [convert_to_openai_tool(tool) for tool in self.tools])
        # Before the hold: a tool the provider rejects here must not cost anything.
        model = self.model.bind_tools(self.tools) if self.tools else self.model
        reservation = await ledger.hold(
            self.sessions,
            self.payer,
            purpose=self.purpose,
            model=self.model_id,
            price=self.price,
            markup_percent=self.markup_percent,
            amount=hold_amount(self.price, bound, self.max_output, self.markup_percent),
            from_widget=self.from_widget,
        )
        trace = CallTrace(
            purpose=self.purpose,
            model=self.model_id,
            messages=messages,
            with_text=self.trace_text and not self.from_widget,
            metadata={
                "tenant_id": str(self.payer.tenant_id),
                "assistant_id": str(self.payer.assistant_id),
                "reservation_id": str(reservation),
                "from_widget": self.from_widget,
            },
        )
        try:
            if on_text is None:
                reply = await model.ainvoke(list(messages))
            else:
                reply = await _streamed(model, messages, on_text)
        except Exception as error:
            trace.failed(error)
            # Otherwise the hold stays, and the stale-hold job charges it.
            if never_billed(error):
                await ledger.settle(self.sessions, self.payer.tenant_id, reservation, None)
            raise
        assert isinstance(reply, AIMessage)
        usage, cost = usage_of(reply), None
        if usage is not None:  # without it the hold stays and is charged in full
            cost = await ledger.settle(self.sessions, self.payer.tenant_id, reservation, usage)
        self.spent_nanos += cost or 0
        trace.succeeded(reply, usage, cost)
        return reply
