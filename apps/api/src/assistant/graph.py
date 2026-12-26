"""The agent as a LangGraph graph.

    history? -> rewrite -> search (always) -> model -> tools -> model ...

The graph runs the first search itself, so an answer can never skip the documents.
The model may then search twice more, refuse with a tool, or answer.
"""

import re
from collections.abc import Awaitable, Callable, Sequence
from typing import Any, TypedDict

from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from assistant import prompts
from assistant.schemas import Citation, Turn
from retrieval.service import Passage

MAX_SEARCHES = 3
MAX_MODEL_CALLS = MAX_SEARCHES + 1
# Every way a model writes a citation: [1], [1, 2], [2-4], [source 3], 【4】.
_ONE = r"[\[【]\s*(?:(?:source|passage)\s*)?\d+(?:\s*[,\-–—]\s*\d+)*\s*[\]】]"
CITATION = re.compile(rf"\s?(?:{_ONE})+", re.IGNORECASE)  # a run of them, as one
CODE = re.compile(r"(```.*?```|`[^`\n]*`)", re.DOTALL)  # `items[0]` is not a citation
MAX_REASON = 300
MAX_QUERY = 2000

NO_DOCUMENTS = "there are no documents to answer from"
GAVE_UP = "no answer was found in the documents"

Search = Callable[[str], Awaitable[list[Passage]]]
Call = Callable[[Sequence[BaseMessage]], Awaitable[AIMessage]]


class search_documents(BaseModel):
    """Search the business's documents again, with different words."""

    query: str = Field(description="What to look for")


class cannot_answer(BaseModel):
    """Say that the documents do not answer the question."""

    reason: str = Field(description="What is missing, in one sentence")


TOOLS = (search_documents, cannot_answer)


class State(TypedDict, total=False):
    question: str
    history: Sequence[Turn]
    query: str
    passages: list[Passage]  # its position plus one is its citation number
    searches: int
    messages: list[BaseMessage]
    calls: int
    text: str
    refusal: str | None


def _number(known: list[Passage], found: list[Passage]) -> list[tuple[int, Passage]]:
    """Give new passages the next numbers; one seen before keeps its own."""
    numbered = []
    for passage in found:
        ids = [p.chunk_id for p in known]
        if passage.chunk_id not in ids:
            known.append(passage)
            ids.append(passage.chunk_id)
        numbered.append((ids.index(passage.chunk_id) + 1, passage))
    return numbered


def _numbers(run: str, last: int) -> list[int]:
    """The passages a run of citations names, ranges filled in, unreal ones left out."""
    named: list[int] = []
    for low, high in re.findall(r"(\d+)(?:\s*[\-–—]\s*(\d+))?", run):
        first, end = int(low), int(high or low)
        named.extend(range(max(first, 1), min(end, last) + 1))
    return list(dict.fromkeys(named))


def cite(text: str, passages: Sequence[Passage]) -> tuple[str, list[Citation]]:
    """Drop every citation of something that was not retrieved."""
    used: dict[int, Passage] = {}

    def checked(match: re.Match[str]) -> str:
        real = _numbers(match[0], len(passages))
        used.update((n, passages[n - 1]) for n in real)
        if not real:
            return ""
        space = " " if match[0][0].isspace() else ""
        return space + "".join(f"[{n}]" for n in real)

    parts = CODE.split(text)  # the odd ones are code
    cleaned = "".join(p if i % 2 else CITATION.sub(checked, p) for i, p in enumerate(parts))
    return cleaned.strip(), [Citation(n, used[n]) for n in sorted(used)]


def build(
    *,
    search: Search,
    rewrite: Call,
    answer: Call,
    instructions: str,
    words: int,
    summary: str = "",
) -> Any:
    async def rewrite_node(state: State) -> State:
        if not state.get("history") and not summary:
            return {"query": state["question"]}
        reply = await rewrite(
            [
                SystemMessage(prompts.REWRITE),
                HumanMessage(prompts.conversation(state["history"], state["question"], summary)),
            ]
        )
        # Cut: it is embedded and billed once for every passage reranked.
        return {"query": reply.text.strip()[:MAX_QUERY] or state["question"]}

    async def first_search(state: State) -> State:
        known: list[Passage] = []
        found = _number(known, await search(state["query"]))
        if not found:
            return {"searches": 1, "passages": [], "refusal": NO_DOCUMENTS}
        messages: list[BaseMessage] = [
            SystemMessage(prompts.system(instructions, words)),
            HumanMessage(
                prompts.question(found, state["query"], state.get("history", []), summary)
            ),
        ]
        return {"searches": 1, "passages": known, "messages": messages, "calls": 0}

    async def model(state: State) -> State:
        reply = await answer(state["messages"])
        update: State = {"messages": [*state["messages"], reply], "calls": state["calls"] + 1}
        for call in reply.tool_calls:
            if call["name"] == "cannot_answer":
                # The model's words, possibly steered by a document: no citations, not long.
                reason, _ = cite(str(call["args"].get("reason") or ""), [])
                update["refusal"] = reason[:MAX_REASON] or GAVE_UP
                return update
        if not reply.tool_calls:
            update["text"] = reply.text.strip()
            if not update["text"]:
                update["refusal"] = GAVE_UP
        elif update["calls"] >= MAX_MODEL_CALLS:
            update["refusal"] = GAVE_UP
        return update

    async def tools(state: State) -> State:
        reply = state["messages"][-1]
        assert isinstance(reply, AIMessage)
        known, searches = list(state["passages"]), state["searches"]
        results: list[BaseMessage] = []
        for call in reply.tool_calls:  # each one must be answered
            query = str(call["args"].get("query") or "").strip()
            if call["name"] != "search_documents" or not query:
                content = "That is not something you can do."
            elif searches >= MAX_SEARCHES:
                content = "No searches are left. Answer from what you have, or call cannot_answer."
            else:
                searches += 1
                content = prompts.passages(_number(known, await search(query[:MAX_QUERY])))
            results.append(ToolMessage(content, tool_call_id=call["id"]))
        return {
            "messages": [*state["messages"], *results],
            "passages": known,
            "searches": searches,
        }

    graph = StateGraph(State)
    graph.add_node("rewrite", rewrite_node)
    graph.add_node("search", first_search)
    graph.add_node("model", model)
    graph.add_node("tools", tools)
    graph.add_edge(START, "rewrite")
    graph.add_edge("rewrite", "search")
    graph.add_conditional_edges("search", lambda s: END if s.get("refusal") else "model")
    graph.add_conditional_edges(
        "model", lambda s: END if s.get("refusal") or s.get("text") else "tools"
    )
    graph.add_edge("tools", "model")
    return graph.compile()
