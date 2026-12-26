"""Which pages of a new file were parsed before. Pure: no database, no provider.

A page is known by what it looks like and says, so a re-saved file or an inserted page
does not change the others. The picture leaves out the top and bottom strips, where page
numbers sit. Words there still count, less the page number itself: a wrong "changed" only
costs money, a wrong "unchanged" keeps outdated text.
"""

import hashlib
import re
from collections.abc import Mapping, Sequence

import pypdfium2
from pydantic import BaseModel

from ingestion.limits import PDFIUM
from ingestion.schemas import Element, ParsedDocument, ParsedFile

MARGIN = 0.06  # of the page's height, at the top and at the bottom
MAX_PIXELS = 1000  # the longer side of the picture that is compared
# Fingerprints made differently cannot be compared. Raise the number when this file changes.
FINGERPRINTER = f"1 {pypdfium2.version.PDFIUM_INFO}"
BARE_NUMBER = re.compile(r"^[\W_]*\d{1,4}([\W_]+\d{1,4})?[\W_]*$")
PAGE_OF = re.compile(r"\bpage\s*\d+(\s*(of|/)\s*\d+)?", re.IGNORECASE)


class Source(BaseModel):
    version: int  # an earlier version of the document
    page: int


class PagePlan(BaseModel):
    """Saved before a parse is sent, so that a retry reads the same pages."""

    parser: str  # the parser's version: another one reads pages differently
    fingerprinter: str = FINGERPRINTER
    fingerprints: list[str] = []  # of this version's own pages, for the next one
    reused: dict[int, Source] = {}  # by the new page, from 1


def fingerprints(data: bytes) -> list[str]:
    with PDFIUM:  # the library is not thread-safe
        document = pypdfium2.PdfDocument(data)
        try:
            document.init_forms()  # or what was typed into a form is not drawn
            return [_fingerprint(document[number]) for number in range(len(document))]
        finally:
            document.close()


def _fingerprint(page: pypdfium2.PdfPage) -> str:
    width, height = page.get_size()
    scale = min(1.0, MAX_PIXELS / max(width, height))
    strip = height * MARGIN
    bitmap = page.render(scale=scale, crop=(0, strip, 0, strip), may_draw_forms=True)
    left, bottom, right, top = page.get_bbox()
    inner = (top - bottom) * MARGIN
    text = page.get_textpage()
    body = text.get_text_bounded(left, bottom + inner, right, top - inner)
    edges = [
        _without_page_numbers(text.get_text_bounded(left, low, right, high))
        for low, high in ((bottom, bottom + inner), (top - inner, top))
    ]
    words = "\n".join([f"{width:.0f}x{height:.0f}", body, *edges])
    digest = hashlib.sha256(words.encode("utf-8", "replace"))
    digest.update(bytes(bitmap.buffer))
    return digest.hexdigest()


def _without_page_numbers(strip: str) -> str:
    lines = (PAGE_OF.sub("page", line.strip()) for line in strip.splitlines())
    return "\n".join(line for line in lines if line and not BARE_NUMBER.match(line))


def matches(new: Sequence[str], old: Sequence[str]) -> dict[int, int]:
    """New page -> old page, both from 1. Matched by content, not position."""
    first: dict[str, int] = {}
    for number, fingerprint in enumerate(old, start=1):
        first.setdefault(fingerprint, number)
    return {
        number: first[fingerprint]
        for number, fingerprint in enumerate(new, start=1)
        if fingerprint in first
    }


def combine(
    total: int,
    reused: Mapping[int, Source],
    earlier: Mapping[int, ParsedFile],
    fresh: ParsedFile | None,
) -> ParsedFile:
    """One document in page order. Figures are renamed, as each side numbers its own."""
    elements: list[Element] = []
    figures: dict[str, bytes] = {}
    for page in range(1, total + 1):
        if known := reused.get(page):
            source, old = earlier[known.version], known.page
        elif fresh:
            source, old = fresh, page
        else:
            continue
        for element in source.document.elements:
            if element.page != old:
                continue
            image = None
            if element.image and (data := source.figures.get(element.image)) is not None:
                image = f"figure-{len(figures) + 1}.png"
                figures[image] = data
            elements.append(element.model_copy(update={"page": page, "image": image}))
    return ParsedFile(ParsedDocument(pages=total, elements=elements), figures)
