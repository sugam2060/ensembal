"""Embeddings, which cannot be made without paying: hold, embed, settle."""

import logging
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from openai import AsyncOpenAI

from billing import ledger
from billing.money import Price, Usage, hold_amount
from llm.metered import never_billed
from llm.trace import trace_usage

logger = logging.getLogger(__name__)

# Well under the provider's limits of 2048 inputs and 300,000 tokens a request.
BATCH_ITEMS = 100
BATCH_BYTES = 200_000


def batches(texts: Sequence[str]) -> Iterator[list[str]]:
    batch: list[str] = []
    size = 0
    for text in texts:
        length = len(text.encode())
        if batch and (len(batch) == BATCH_ITEMS or size + length > BATCH_BYTES):
            yield batch
            batch, size = [], 0
        batch.append(text)
        size += length
    if batch:
        yield batch


@dataclass
class MeteredEmbedder:
    client: AsyncOpenAI
    sessions: ledger.Sessions
    payer: ledger.Payer
    model_id: str
    price: Price
    markup_percent: int = 100
    from_widget: bool = False  # counts against the daily limit
    spent_nanos: int = 0  # settled by this instance

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """One batch. Refused before the provider is reached if it cannot be afforded."""
        bound = sum(len(text.encode()) for text in texts)  # a token is at least a byte
        reservation = await ledger.hold(
            self.sessions,
            self.payer,
            purpose="embedding",
            model=self.model_id,
            price=self.price,
            markup_percent=self.markup_percent,
            amount=hold_amount(self.price, bound, 0, self.markup_percent),
            from_widget=self.from_widget,
        )
        try:
            reply = await self.client.embeddings.create(model=self.model_id, input=list(texts))
        except Exception as error:
            if never_billed(error):
                await ledger.settle(self.sessions, self.payer.tenant_id, reservation, None)
            trace_usage("embedding", self.model_id, len(texts), None, self.payer, error)
            raise
        usage = Usage(input=reply.usage.total_tokens)
        cost = await ledger.settle(self.sessions, self.payer.tenant_id, reservation, usage)
        self.spent_nanos += cost or 0
        trace_usage("embedding", self.model_id, len(texts), cost, self.payer)
        return [item.embedding for item in sorted(reply.data, key=lambda item: item.index)]
