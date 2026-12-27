"""Answering one question with an assistant's documents and settings."""

import logging
from collections.abc import Callable, Sequence
from uuid import UUID

from langchain_core.messages import AIMessage, BaseMessage

from assistant import graph
from assistant.schemas import AgentConfig, AgentReply, Turn, Visit
from assistant.stream import AnswerStream
from billing import ledger
from core.errors import AppError, ServiceUnavailableError
from llm.factory import metered_chat, require_chat_key
from llm.metered import MeteredChat
from retrieval.service import Passage, RetrievalService

logger = logging.getLogger(__name__)


async def _ask(
    chat: MeteredChat,
    messages: Sequence[BaseMessage],
    on_text: Callable[[str], None] | None = None,
) -> AIMessage:
    try:
        return await chat.invoke(messages, on_text)
    except AppError:
        raise
    except Exception as error:  # the type only: a provider can repeat the request
        logger.warning("model call failed: %s", type(error).__name__)
        raise ServiceUnavailableError("the model did not answer, try again") from error


class AgentService:
    def __init__(self, sessions: ledger.Sessions, retrieval: RetrievalService) -> None:
        self.sessions = sessions
        self.retrieval = retrieval

    async def answer(
        self,
        tenant_id: UUID,
        assistant_id: UUID,
        question: str,
        history: Sequence[Turn],
        config: AgentConfig,
        *,
        trace_text: bool = False,  # for eval runs only, never for a visitor
        version_id: UUID | None = None,  # published: search only what it froze
        document_versions: Sequence[UUID] | None = None,  # evals: what the run recorded
        visit: Visit | None = None,
    ) -> AgentReply:
        """Charged to the assistant. No transaction is open while a model runs."""
        await require_chat_key(self.sessions, config.model)
        payer = ledger.Payer(tenant_id, assistant_id)
        tuning = config.tuning
        from_widget = visit is not None
        answering = await metered_chat(
            self.sessions,
            payer,
            config.model,
            purpose="answer",
            max_output=tuning.max_output_tokens,
            effort=tuning.effort,
            tools=graph.TOOLS,
            trace_text=trace_text,
            from_widget=from_widget,
        )
        searched = 0

        async def search(query: str) -> list[Passage]:
            nonlocal searched
            found = await self.retrieval.search(
                tenant_id,
                assistant_id,
                query,
                top_k=tuning.retrieval_top_k,
                top_n=tuning.rerank_top_n,
                version_id=version_id,
                document_versions=document_versions,
                from_widget=from_widget,
            )
            searched += found.cost_nanos
            return found.passages

        stream = AnswerStream(visit.on_text) if visit else None

        async def reply(messages: Sequence[BaseMessage], show: bool) -> AIMessage:
            # Nothing is shown that the guard may still throw away.
            if stream is None or not show:
                return await _ask(answering, messages)
            stream.start()
            said = await _ask(answering, messages, stream.feed)
            stream.finish(searching=bool(said.tool_calls))
            return said

        agent = graph.build(
            search=search,
            answer=reply,
            instructions=config.instructions,
            words=tuning.max_answer_words,
            summary=visit.summary if visit else "",
        )
        state = await agent.ainvoke({"question": question, "history": list(history)})

        return AgentReply(
            text=state.get("text", ""),
            refusal=state.get("refusal"),
            passages=state.get("passages", []),
            query=state.get("query", question),
            searches=state.get("searches", 0),
            cost_nanos=searched + answering.spent_nanos,
        )
