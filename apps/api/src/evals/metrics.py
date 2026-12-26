"""The scores. Whether a quoted passage was found is plain code; the rest asks a judge."""

import math
from collections.abc import Sequence
from typing import Protocol

from llm.metered import MeteredChat


def normalised(text: str) -> str:
    return " ".join(text.split()).casefold()


def quote_ranks(quotes: Sequence[str], passages: Sequence[str]) -> list[int | None]:
    """For each quote, the position (from 1) of the first passage that contains it."""
    texts = [normalised(passage) for passage in passages]
    return [
        next((i for i, text in enumerate(texts, 1) if normalised(quote) in text), None)
        for quote in quotes
    ]


def recall_and_rank(quotes: Sequence[str], passages: Sequence[str]) -> tuple[float, float]:
    """(share of quotes found, one over the rank of the first one found)."""
    ranks = quote_ranks(quotes, passages)
    found = [rank for rank in ranks if rank is not None]
    return len(found) / len(ranks), 1 / min(found) if found else 0.0


class Judge(Protocol):
    async def context_precision(self, question: str, reference: str, texts: list[str]) -> float: ...
    async def context_recall(self, question: str, reference: str, texts: list[str]) -> float: ...
    async def faithfulness(self, question: str, answer: str, texts: list[str]) -> float | None: ...
    async def correct(self, question: str, answer: str, reference: str) -> bool: ...


class RagasJudge:
    """RAGAS metrics, asking our metered model."""

    def __init__(self, chat: MeteredChat) -> None:
        # Imported here: RAGAS takes seconds to load and only a run needs it.
        from ragas.metrics import collections as ragas

        from llm.judge import MeteredJudge

        llm = MeteredJudge(chat)
        self._precision = ragas.ContextPrecisionWithReference(llm=llm)
        self._recall = ragas.ContextRecall(llm=llm)
        self._faithfulness = ragas.Faithfulness(llm=llm)
        self._goal = ragas.AgentGoalAccuracyWithReference(llm=llm)

    async def context_precision(self, question: str, reference: str, texts: list[str]) -> float:
        result = await self._precision.ascore(
            user_input=question, reference=reference, retrieved_contexts=texts
        )
        return float(result.value)

    async def context_recall(self, question: str, reference: str, texts: list[str]) -> float:
        result = await self._recall.ascore(
            user_input=question, retrieved_contexts=texts, reference=reference
        )
        return float(result.value)

    async def faithfulness(self, question: str, answer: str, texts: list[str]) -> float | None:
        """None when the answer makes no statement that could be checked."""
        result = await self._faithfulness.ascore(
            user_input=question, response=answer, retrieved_contexts=texts
        )
        return None if math.isnan(result.value) else float(result.value)

    async def correct(self, question: str, answer: str, reference: str) -> bool:
        from ragas.messages import AIMessage, HumanMessage

        result = await self._goal.ascore(
            user_input=[HumanMessage(content=question), AIMessage(content=answer)],
            reference=reference,
        )
        return float(result.value) >= 1
