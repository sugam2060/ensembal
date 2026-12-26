from dataclasses import dataclass
from typing import Literal

from retrieval.service import Passage
from workspaces.schemas import Tuning


@dataclass(frozen=True)
class AgentConfig:
    """What an assistant version decides about how it answers."""

    model: str
    instructions: str
    tuning: Tuning


@dataclass(frozen=True)
class Turn:
    role: Literal["user", "assistant"]
    text: str


@dataclass(frozen=True)
class Citation:
    number: int  # as written in the answer
    passage: Passage


@dataclass(frozen=True)
class AgentReply:
    text: str  # empty when it refused
    refusal: str | None
    citations: list[Citation]
    passages: list[Passage]  # everything retrieved, in the order it was numbered
    query: str  # what was searched for first
    searches: int
    cost_nanos: int
