from typing import Literal

from pydantic import BaseModel


class LongContextPrice(BaseModel):
    """Applies to the whole request once the prompt is over `over_tokens`."""

    over_tokens: int
    input_nanos_per_token: int
    output_nanos_per_token: int


class ModelInfo(BaseModel):
    model_id: str
    provider: Literal["anthropic", "openai"]
    display_name: str
    input_nanos_per_token: int
    output_nanos_per_token: int
    long_context: LongContextPrice | None
