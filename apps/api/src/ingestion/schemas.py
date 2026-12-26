"""What parsing produces: the document's parts in reading order. Chunking reads this."""

from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class Element(BaseModel):
    kind: Literal["heading", "text", "table", "figure"]
    page: int
    # A table as Markdown. For a figure, its caption and any words inside it.
    text: str = ""
    level: int | None = None  # headings only
    image: str | None = None  # figures only: a PNG beside the parsed file


class ParsedDocument(BaseModel):
    pages: int
    elements: list[Element]


@dataclass(frozen=True)
class ParsedFile:
    document: ParsedDocument
    figures: dict[str, bytes]  # by the name an element refers to


@dataclass(frozen=True)
class ParseJob:
    """A parse the provider has accepted, and the hold that pays for it."""

    job_id: str
    reservation_id: UUID


class ParseError(Exception):
    """`code` is what the document's row records."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code
