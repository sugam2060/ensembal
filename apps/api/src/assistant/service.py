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

REWRITE_OUTPUT = 2048  # a question, and the reasoning before it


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
        known: list[Passage] = []  # numbered as the graph numbers them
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
        rewriting = await metered_chat(
            self.sessions,
            payer,
            config.model,
            purpose="rewrite",
            max_output=REWRITE_OUTPUT,
            effort="low",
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
            seen = {p.chunk_id for p in known}
            known.extend(p for p in found.passages if p.chunk_id not in seen)
            return found.passages

        async def rewrite(messages: Sequence[BaseMessage]) -> AIMessage:
            return await _ask(rewriting, messages)

        stream = AnswerStream(visit.on_text, known) if visit else None

        async def reply(messages: Sequence[BaseMessage]) -> AIMessage:
            if stream is None:
                return await _ask(answering, messages)
            stream.start()
            said = await _ask(answering, messages, stream.feed)
            stream.finish(searching=bool(said.tool_calls))
            return said

        agent = graph.build(
            search=search,
            rewrite=rewrite,
            answer=reply,
            instructions=config.instructions,
            words=tuning.max_answer_words,
            summary=visit.summary if visit else "",
        )
        state = await agent.ainvoke({"question": question, "history": list(history)})

        refusal = state.get("refusal")
        passages = state.get("passages", [])
        text, citations = ("", []) if refusal else graph.cite(state["text"], passages)
        if not refusal and not text:  # nothing but citations of things never retrieved
            refusal = graph.GAVE_UP
        return AgentReply(
            text=text,
            refusal=refusal,
            citations=citations,
            passages=passages,
            query=state["query"],
            searches=state.get("searches", 0),
            cost_nanos=searched + answering.spent_nanos + rewriting.spent_nanos,
        )
