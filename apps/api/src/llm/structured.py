"""A reply in a given shape, from any chat model.

Asked for as JSON text rather than a forced tool call: some Claude models reject
forced tool choice, and this works the same with both providers.
"""

import json

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from pydantic import BaseModel, ValidationError

from llm.metered import MeteredChat


class UnreadableReply(Exception):
    """The model did not answer in the shape asked for, twice."""


async def ask_json[Shape: BaseModel](
    chat: MeteredChat, prompt: str, shape: type[Shape], *, system: str | None = None
) -> Shape:
    wanted = json.dumps(shape.model_json_schema())
    messages: list[BaseMessage] = [SystemMessage(system)] if system else []
    messages.append(
        HumanMessage(
            f"{prompt}\n\nReply with one JSON object that follows this JSON schema, "
            f"and nothing else:\n{wanted}"
        )
    )
    for attempt in (1, 2):
        reply = await chat.invoke(messages)
        text = reply.text
        try:
            return shape.model_validate_json(text[text.find("{") : text.rfind("}") + 1])
        except ValidationError:
            if attempt == 2:
                break
            messages = [*messages, reply, HumanMessage("That did not follow the schema. Again.")]
    raise UnreadableReply(shape.__name__)
