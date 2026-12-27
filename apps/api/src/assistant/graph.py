"""The agent as a LangGraph graph: a ReAct loop with search as a tool.

    model -> tools -> model ... -> end
           -> search (the guard) -> model

The model decides when to search. One thing is not left to it: it may not settle a
question without having looked, unless it was only a greeting, thanks or goodbye.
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
from assistant.schemas import Turn
from retrieval.service import Passage

MAX_SEARCHES = 3
MAX_MODEL_CALLS = MAX_SEARCHES + 1
# Every way a model writes a reference mark: [1], [1, 2], [2-4], [source 3], 【4】.
_ONE = r"[\[【]\s*(?:(?:source|passage)\s*)?\d+(?:\s*[,\-–—]\s*\d+)*\s*[\]】]"
CITATION = re.compile(rf"\s?(?:{_ONE})+", re.IGNORECASE)  # a run of them, as one
CODE = re.compile(r"(```.*?```|`[^`\n]*`)", re.DOTALL)  # `items[0]` is not a mark
MAX_REPLY = 600  # of what is said when it cannot answer
MAX_QUERY = 2000

FALLBACK = "Sorry, I can't help with that one. The team can answer it by email."

_PHRASE = (
    r"(?:hi+|hello|hey+|hiya|yo|good (?:morning|afternoon|evening|day)|how are you(?: doing)?"
    r"|nice to meet you|thanks(?: (?:a lot|so much|very much))?"
    r"|thank you(?: (?:so much|very much))?|ok|okay|great|cool|perfect|(?:good ?)?bye"
    r"|see (?:you|ya)|cheers)"
)
SMALL_TALK = re.compile(rf"(?:{_PHRASE}(?: there)?\b[\s,.!?]*)+")
MAX_SMALL_TALK = 80

Search = Callable[[str], Awaitable[list[Passage]]]
# The second argument says whether this reply may be shown while it is being written.
Answer = Callable[[Sequence[BaseMessage], bool], Awaitable[AIMessage]]


class search_documents(BaseModel):
    """Look up what the business has written. Use it before answering any question of fact."""

    query: str = Field(description="What to look for")


class cannot_answer(BaseModel):
    """Use when what you looked up does not hold the answer."""

    reply: str = Field(
        description="What to say to the visitor, in your own voice and following the business's "
        "instructions, without mentioning documents or searching"
    )


TOOLS = (search_documents, cannot_answer)


class State(TypedDict, total=False):
    question: str
    history: Sequence[Turn]
    query: str  # what was searched for first
    passages: list[Passage]
    searches: int
    messages: list[BaseMessage]
    calls: int
    text: str
    refusal: str | None  # what to say when it cannot answer
    look: bool  # it settled without looking: search, then ask again


def is_small_talk(text: str) -> bool:
    said = text.strip().lower()
    return len(said) <= MAX_SMALL_TALK and SMALL_TALK.fullmatch(said) is not None


def strip_marks(text: str) -> str:
    """Remove reference marks such as [1]. The model is told to write none."""
    parts = CODE.split(text)  # the odd ones are code
    return "".join(p if i % 2 else CITATION.sub("", p) for i, p in enumerate(parts)).strip()


def _collect(known: list[Passage], found: list[Passage]) -> None:
    seen = {p.chunk_id for p in known}
    known.extend(p for p in found if p.chunk_id not in seen)


def _refusal(said: str) -> str:
    # The model's words, possibly steered by a document: no marks, and not long.
    return strip_marks(said)[:MAX_REPLY] or FALLBACK


def build(
    *,
    search: Search,
    answer: Answer,
    instructions: str,
    words: int,
    summary: str = "",
) -> Any:
    system = SystemMessage(prompts.system(instructions, words))

    def asked(state: State, found: list[Passage] | None = None) -> list[BaseMessage]:
        text = prompts.question(state["question"], state["history"], summary, found)
        return [system, HumanMessage(text)]

    def may_settle(state: State) -> bool:
        """It has looked, or there was nothing to look up."""
        return state.get("searches", 0) > 0 or is_small_talk(state["question"])

    async def model(state: State) -> State:
        messages = state.get("messages") or asked(state)
        reply = await answer(messages, may_settle(state))
        calls = state.get("calls", 0) + 1
        update: State = {"messages": [*messages, reply], "calls": calls, "look": False}
        searching = any(c["name"] == "search_documents" for c in reply.tool_calls)
        if not may_settle(state):
            if not searching:
                update["look"] = True
                return update
        else:
            for call in reply.tool_calls:
                if call["name"] == "cannot_answer":
                    update["refusal"] = _refusal(str(call["args"].get("reply") or ""))
                    return update
        if not reply.tool_calls:
            text = strip_marks(reply.text)
            nothing_found = state.get("searches", 0) > 0 and not state.get("passages")
            if nothing_found or not text:
                update["refusal"] = _refusal(text)
            else:
                update["text"] = text
        elif calls >= MAX_MODEL_CALLS:
            update["refusal"] = FALLBACK
        return update

    async def forced_search(state: State) -> State:
        """The guard. What the model said without looking is dropped."""
        query = state["question"][:MAX_QUERY]
        known: list[Passage] = []
        found = await search(query)
        _collect(known, found)
        return {
            "messages": asked(state, found),
            "passages": known,
            "searches": 1,
            "query": query,
        }

    async def tools(state: State) -> State:
        reply = state["messages"][-1]
        assert isinstance(reply, AIMessage)
        known, searches = list(state.get("passages", [])), state.get("searches", 0)
        first = state.get("query")
        results: list[BaseMessage] = []
        for call in reply.tool_calls:  # each one must be answered
            query = str(call["args"].get("query") or "").strip()[:MAX_QUERY]
            if call["name"] != "search_documents" or not query:
                content = "That is not something you can do now."
            elif searches >= MAX_SEARCHES:
                content = "No searches are left. Answer from what you have, or call cannot_answer."
            else:
                searches += 1
                first = first or query
                found = await search(query)
                _collect(known, found)
                content = prompts.passages(found)
            results.append(ToolMessage(content, tool_call_id=call["id"]))
        update: State = {
            "messages": [*state["messages"], *results],
            "passages": known,
            "searches": searches,
        }
        if first:
            update["query"] = first
        return update

    def after_model(state: State) -> str:
        if state.get("refusal") or state.get("text"):
            return END
        return "search" if state.get("look") else "tools"

    graph = StateGraph(State)
    graph.add_node("model", model)
    graph.add_node("search", forced_search)
    graph.add_node("tools", tools)
    graph.add_edge(START, "model")
    graph.add_conditional_edges("model", after_model)
    graph.add_edge("search", "model")
    graph.add_edge("tools", "model")
    return graph.compile()
