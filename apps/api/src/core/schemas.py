"""Base classes for request bodies."""

from pydantic import BaseModel, ConfigDict


class Input(BaseModel):
    """Unknown fields are an error: nothing such as raw CSS or temperature slips through."""

    model_config = ConfigDict(extra="forbid")
