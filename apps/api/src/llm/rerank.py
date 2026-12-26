"""Voyage reranking, which cannot be done without paying: hold, rank, settle.

Plain HTTP, not a wrapper library: we need the token count the reply was billed for.
"""

import logging
from asyncio import sleep
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import httpx

from billing import ledger
from billing.money import Price, Usage, hold_amount
from core.errors import ServiceUnavailableError
from llm.trace import trace_usage

logger = logging.getLogger(__name__)

URL = "https://api.voyageai.com/v1/rerank"
# Seconds to wait before asking again after "too many requests". The limit is per minute.
QUICK = (2, 5)  # someone is waiting for the reply
PATIENT = (20, 30, 40)  # a background run: long enough for the minute to pass
PER_DOCUMENT_TOKENS = 16  # room for what the provider adds around each pair


@dataclass
class MeteredReranker:
    new_client: Callable[[], httpx.AsyncClient]  # one a call, closed after it
    sessions: ledger.Sessions
    payer: ledger.Payer
    model_id: str
    price: Price
    markup_percent: int = 100
    from_widget: bool = False  # counts against the daily limit
    waits: Sequence[int] = QUICK
    spent_nanos: int = 0  # settled by this instance

    async def rerank(self, query: str, documents: Sequence[str]) -> list[tuple[int, float]]:
        """(index, score) for each document, best first."""
        # Billed as the query once per document plus the documents; a token is at least a byte.
        bound = sum(len(query.encode()) + len(d.encode()) + PER_DOCUMENT_TOKENS for d in documents)
        reservation = await ledger.hold(
            self.sessions,
            self.payer,
            purpose="rerank",
            model=self.model_id,
            price=self.price,
            markup_percent=self.markup_percent,
            amount=hold_amount(self.price, bound, 0, self.markup_percent),
            from_widget=self.from_widget,
        )
        try:
            response = await self._post(
                {"query": query, "documents": list(documents), "model": self.model_id}
            )
            response.raise_for_status()
            reply = response.json()
            ranked = [(int(d["index"]), float(d["relevance_score"])) for d in reply["data"]]
            usage = Usage(input=int(reply["usage"]["total_tokens"]))
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as error:
            status = error.response.status_code if isinstance(error, httpx.HTTPStatusError) else 0
            refused = 400 <= status < 500
            # The type and status only: the reply can repeat the request.
            logger.warning("rerank failed: %s status %s", type(error).__name__, status or "none")
            # Refused or never sent costs nothing. Anything else may be billed: the hold stays.
            unsent = httpx.ConnectError | httpx.ConnectTimeout | httpx.LocalProtocolError
            if refused or isinstance(error, unsent):
                await ledger.settle(self.sessions, self.payer.tenant_id, reservation, None)
            trace_usage("rerank", self.model_id, len(documents), None, self.payer, error)
            raise ServiceUnavailableError("search ranking is unavailable, try again") from error
        cost = await ledger.settle(self.sessions, self.payer.tenant_id, reservation, usage)
        self.spent_nanos += cost or 0
        trace_usage("rerank", self.model_id, len(documents), cost, self.payer)
        return ranked

    async def _post(self, body: dict[str, object]) -> httpx.Response:
        """Asks again while rate limited. A 429 is not billed, so one hold covers it."""
        async with self.new_client() as client:
            response = await client.post(URL, json=body)
            for wait in self.waits:
                if response.status_code != 429:
                    break
                logger.info("rerank rate limited, asking again in %s s", wait)
                await sleep(wait)
                response = await client.post(URL, json=body)
        return response
