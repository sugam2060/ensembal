import re
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints, field_validator

from core.schemas import Input

# Postgres cannot store NUL in text, so refuse it here with a 422.
NO_NUL = r"^[^\x00]*$"
# What a browser sends as Origin. The table has the same check.
ORIGIN = re.compile(r"https?://[a-z0-9.-]+(:[0-9]{1,5})?")
MAX_MESSAGE = 2000


def _words(maximum: int) -> StringConstraints:
    return StringConstraints(
        strip_whitespace=True, min_length=1, max_length=maximum, pattern=NO_NUL
    )


class Appearance(BaseModel):
    """What the loader needs to draw its button, before there is any chat."""

    color: str
    position: Literal["left", "right"]
    mode: Literal["auto", "light", "dark"]
    corners: Literal["round", "soft", "square"]
    title: str


class SessionInfo(BaseModel):
    token: str
    expires_in: int  # seconds


class ChatIn(Input):
    message_id: UUID  # the same one again is a retry
    message: Annotated[str, _words(MAX_MESSAGE)]


class TicketIn(Input):
    email: str = Field(max_length=320, pattern=r"^[^@\s\x00]+@[^@\s\x00]+\.[^@\s\x00]+$")
    question: Annotated[str, _words(MAX_MESSAGE)]


class Source(BaseModel):
    number: int
    title: str
    page: int | None


class Said(BaseModel):
    role: Literal["user", "assistant"]
    text: str
    cannot_answer: bool
    citations: list[Source]


class Transcript(BaseModel):
    messages: list[Said]


# --- for the business, in the dashboard ---


class OriginsIn(Input):
    origins: list[str] = Field(max_length=20)

    @field_validator("origins")
    @classmethod
    def as_a_browser_sends_them(cls, given: list[str]) -> list[str]:
        clean = []
        for value in given:
            origin = value.strip().lower().removesuffix("/")
            scheme = origin.split("://", 1)[0]
            origin = origin.removesuffix(":443" if scheme == "https" else ":80")
            if len(origin) > 255 or not ORIGIN.fullmatch(origin):
                raise ValueError("use an address like https://www.example.com, without a path")
            clean.append(origin)
        return sorted(set(clean))


class LimitIn(Input):
    credits: int | None = Field(ge=0, le=1_000_000)  # null is no limit


class WidgetSettings(BaseModel):
    key: str | None
    script_tag: str | None
    origins: list[str]
    daily_limit_credits: float | None
    spent_today_credits: float


class TicketInfo(BaseModel):
    id: UUID
    email: str
    question: str
    status: Literal["open", "closed"]
    created_at: datetime


class TicketStatusIn(Input):
    status: Literal["open", "closed"]
