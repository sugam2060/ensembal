"""Parsed elements into chunks. Pure: no database, no provider.

A chunk stays inside one section, so editing a section changes only its own chunks,
and the others keep their hashes and vectors. Within a section, some paragraphs end a
chunk because of what they say, so an edit does not move every boundary after it.
Tables and figures are chunks of their own.
"""

import hashlib
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Literal

from ingestion.schemas import Element, ParsedDocument

CHARS_PER_TOKEN = 4  # an estimate, for sizing only; money is held on bytes


@dataclass(frozen=True)
class Piece:
    kind: Literal["text", "table", "figure"]
    heading: str | None  # the section's path, outermost first
    page: int
    content: str  # exactly what is embedded and searched
    image: str | None = None

    @property
    def token_count(self) -> int:
        return estimate_tokens(self.content)

    @property
    def content_hash(self) -> bytes:
        return hashlib.sha256(self.content.encode()).digest()


def estimate_tokens(text: str) -> int:
    return max(-(-len(text) // CHARS_PER_TOKEN), 1)


def ends_chunk(paragraph: str) -> bool:
    """About one paragraph in three, the same ones however the text before them changes."""
    return hashlib.sha256(paragraph.encode()).digest()[0] % 3 == 0


def clean(text: str) -> str:
    """Broken font encodings give NUL characters, which Postgres cannot store."""
    return text.replace("\x00", "").strip()


def split_text(text: str, limit: int) -> Iterator[str]:
    """Break at paragraphs, then sentences, then words, then anywhere."""
    if len(text) <= limit:
        yield text
        return
    for pattern, joiner in ((r"\n\s*\n", "\n\n"), (r"(?<=[.!?।])\s+", " "), (r"\s+", " ")):
        parts = [part for part in re.split(pattern, text) if part]
        if len(parts) > 1:
            packed = ""
            for part in parts:
                if packed and len(packed) + len(joiner) + len(part) > limit:
                    yield from split_text(packed, limit)
                    packed = part
                else:
                    packed = f"{packed}{joiner}{part}" if packed else part
            yield from split_text(packed, limit)
            return
    for start in range(0, len(text), limit):
        yield text[start : start + limit]


def split_table(table: str, limit: int) -> Iterator[str]:
    """By rows, repeating the header so that each piece still says what its columns are."""
    lines = table.splitlines()
    if len(table) <= limit or len(lines) < 4:
        yield from split_text(table, limit)
        return
    start = next((i for i, line in enumerate(lines) if set(line.strip()) <= set("|-: ")), None)
    header = lines[: (start or 0) + 1]
    rows: list[str] = []
    for line in lines[len(header) :]:
        if rows and len("\n".join([*header, *rows, line])) > limit:
            yield "\n".join([*header, *rows])
            rows = []
        rows.append(line)
    yield "\n".join([*header, *rows])


def chunk_document(
    document: ParsedDocument, descriptions: Mapping[str, str], max_tokens: int
) -> list[Piece]:
    limit = max_tokens * CHARS_PER_TOKEN
    pieces: list[Piece] = []
    path: list[tuple[int, str]] = []  # open headings and their levels
    texts: list[str] = []
    page = 1

    def heading() -> str | None:
        # Cut if need be, so that the body always has at least half of the chunk.
        return " > ".join(title for _, title in path)[: limit // 2] or None

    def room() -> int:
        under = heading()
        return limit - len(under) - 2 if under else limit

    def add(
        kind: Literal["text", "table", "figure"], body: str, at: int, image: str | None
    ) -> None:
        under = heading()
        content = f"{under}\n\n{body}" if under else body
        pieces.append(Piece(kind, under, at, content, image))

    def flush() -> None:
        if texts:
            for body in split_text("\n\n".join(texts), room()):
                add("text", body, page, None)
            texts.clear()

    def take(element: Element) -> None:
        nonlocal page
        body = clean(element.text)
        if element.kind == "heading":
            flush()
            level = element.level or 1
            while path and path[-1][0] >= level:
                path.pop()
            path.append((level, body))
        elif element.kind == "text" and body:
            if texts and len("\n\n".join([*texts, body])) > room():
                flush()
            if not texts:
                page = element.page
            texts.append(body)
            if len("\n\n".join(texts)) >= room() // 2 and ends_chunk(body):
                flush()
        elif element.kind == "table" and body:
            flush()
            for rows in split_table(body, room()):
                for part in split_text(rows, room()):  # one row can be too long by itself
                    add("table", part, element.page, None)
        elif element.kind == "figure":
            described = clean(descriptions.get(element.image or "", ""))
            body = "\n".join(part for part in (body, described) if part)
            if body:
                flush()
                for part in split_text(body, room()):
                    add("figure", part, element.page, element.image)

    for element in document.elements:
        take(element)
    flush()
    if not pieces:  # a document of headings only is still searchable
        for element in document.elements:
            for part in split_text(clean(element.text), limit):
                if part:
                    pieces.append(Piece("text", None, element.page, part))
    return pieces
