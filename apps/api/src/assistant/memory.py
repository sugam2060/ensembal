"""Short-term memory: what of a conversation goes back to the model, at a steady cost."""

from collections.abc import Sequence

from langchain_core.messages import HumanMessage, SystemMessage

from assistant import prompts
from assistant.graph import CITATION
from assistant.schemas import Turn
from llm.metered import MeteredChat

KEEP = 6  # messages sent word for word
TURN_CHARS = 1000
SUMMARY_AFTER = 8  # messages before older ones are summarized
SUMMARY_OUTPUT = 1024  # 150 words, and the reasoning before them
SUMMARY_CHARS = 1500


def recent(turns: Sequence[Turn], keep: int = KEEP) -> list[Turn]:
    """The last few, cut short. Old [n] marks would be confused with this turn's passages."""
    return [Turn(t.role, CITATION.sub("", t.text)[:TURN_CHARS]) for t in turns[-keep:]]


async def summarize(chat: MeteredChat, previous: str, turns: Sequence[Turn]) -> str:
    """The earlier summary with these turns worked into it."""
    text = prompts.earlier([Turn(t.role, t.text[:TURN_CHARS]) for t in turns], previous)
    reply = await chat.invoke([SystemMessage(prompts.SUMMARY), HumanMessage(text)])
    return reply.text.strip()[:SUMMARY_CHARS]
