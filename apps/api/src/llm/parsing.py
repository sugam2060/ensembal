"""PDF parsing by LlamaParse, which cannot be called without paying: hold, parse, settle."""

import logging
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from pathlib import PurePosixPath
from urllib.parse import urlsplit
from uuid import UUID

import httpx
from llama_cloud import AsyncLlamaCloud
from llama_cloud.types.parsing_get_response import ParsingGetResponse

from billing import ledger
from billing.money import Price, Usage, hold_amount
from ingestion.schemas import Element, ParsedDocument, ParsedFile, ParseError, ParseJob
from llm.metered import never_billed
from llm.trace import trace_usage

logger = logging.getLogger(__name__)
# The SDK logs a failed job's error message, which can quote the document.
logging.getLogger("llama_cloud").setLevel(logging.CRITICAL)

MODEL = "llamaparse-agentic"
TIER = "agentic"
MAX_FIGURE_BYTES = 10 * 1024 * 1024
MAX_FIGURES = 200
MAX_TOTAL_BYTES = 100 * 1024 * 1024  # all held in memory


def figure_name(url: str) -> str:
    return PurePosixPath(urlsplit(url).path).name


def to_document(result: ParsingGetResponse, figures: Mapping[str, bytes]) -> ParsedFile:
    """The provider's items in reading order. Its file names are not used on our disk."""
    elements: list[Element] = []
    saved: dict[str, bytes] = {}
    pages = result.items.pages if result.items else []
    for page in pages:
        if not page.success:
            raise ParseError("unreadable")
        number = page.page_number
        for item in page.items:
            if item.type == "heading":
                elements.append(
                    Element(kind="heading", page=number, text=item.value, level=item.level)
                )
            elif item.type == "table":
                elements.append(Element(kind="table", page=number, text=item.md))
            elif item.type == "image":
                name = None
                if data := figures.get(figure_name(item.url)):
                    name = f"figure-{len(saved) + 1}.png"
                    saved[name] = data
                elements.append(Element(kind="figure", page=number, text=item.caption, image=name))
            elif item.type not in ("header", "footer") and item.md.strip():
                elements.append(Element(kind="text", page=number, text=item.md))
    return ParsedFile(ParsedDocument(pages=len(pages), elements=elements), saved)


def _number_as_in_the_file(result: ParsingGetResponse, pages: list[int]) -> None:
    """Whether a partial result counts its pages from 1 or as the file does is not said."""
    read = result.items.pages if result.items else []
    numbers = [page.page_number for page in read]
    if numbers == pages:
        return
    if numbers != list(range(1, len(pages) + 1)):
        raise ParseError("unreadable")
    for page, number in zip(read, pages, strict=True):
        page.page_number = number


def _code(error: Exception) -> str:
    """Of asking about a job: gone for good, or worth asking again."""
    return "job_lost" if getattr(error, "status_code", None) == 404 else "provider"


@dataclass
class MeteredParser:
    client: AsyncLlamaCloud
    sessions: ledger.Sessions
    payer: ledger.Payer
    nanos_per_page: int
    version: str
    timeout: float
    markup_percent: int = 100

    async def parse(
        self,
        data: bytes,
        pages: list[int],
        job: ParseJob | None,
        started: Callable[[ParseJob], Awaitable[None]],
    ) -> ParsedFile:
        """Reads `pages` (from 1), and charges for those alone.

        Refused before the file leaves us if the assistant cannot afford every one.

        `job` is one an earlier attempt already sent: it is collected, not sent again.
        `started` saves a new one, so that a crash from here on does not pay twice.
        """
        if job is None:
            job = await self._submit(data, pages)
            await started(job)
        waiting = self.client.with_options(max_retries=3)  # asking again is free
        try:
            # Returns, rather than raises, when the job fails or time runs out.
            done = await waiting.parsing.wait_for_completion(job.job_id, timeout=self.timeout)
        except Exception as error:  # the hold stays: the job was accepted and may be billed
            raise self._failed(len(pages), _code(error), error) from error
        if done.status in ("FAILED", "CANCELLED"):
            await self._release(job.reservation_id)
            raise self._failed(len(pages), "unreadable")
        if done.status != "COMPLETED":  # the hold stays
            raise self._failed(len(pages), "timeout")

        # None if the hold was already closed, by an earlier attempt or as abandoned.
        cost = await ledger.settle(
            self.sessions,
            self.payer.tenant_id,
            job.reservation_id,
            Usage(input=0, output=len(pages)),
        )
        trace_usage("parse", MODEL, len(pages), cost, self.payer)
        try:
            result = await waiting.parsing.get(
                job.job_id, expand=["items", "images_content_metadata"]
            )
            _number_as_in_the_file(result, pages)
            parsed = to_document(result, await self._download(result))
        except ParseError:
            raise
        except Exception as error:
            raise self._failed(len(pages), _code(error), error) from error
        # Elements carry the file's own page numbers: nothing else can be put in its place.
        if not result.items or parsed.document.pages != len(pages):
            raise self._failed(len(pages), "unreadable")
        return parsed

    async def _submit(self, data: bytes, pages: list[int]) -> ParseJob:
        # A "token" here is a page.
        price = Price(input=0, output=self.nanos_per_page, cached_input=0, cache_write=0)
        reservation = await ledger.hold(
            self.sessions,
            self.payer,
            purpose="parse",
            model=MODEL,
            price=price,
            markup_percent=self.markup_percent,
            amount=hold_amount(price, 0, len(pages), self.markup_percent),
        )
        try:
            created = await self.client.parsing.create(
                tier=TIER,
                version=self.version,
                upload_file=("document.pdf", data, "application/pdf"),  # not the user's name
                disable_cache=True,  # they keep no copy of the result for reuse
                output_options={"images_to_save": ["layout"]},
                page_ranges={"target_pages": ",".join(map(str, pages))},
            )
        except Exception as error:
            if never_billed(error):
                await self._release(reservation)
            raise self._failed(len(pages), "provider", error) from error
        return ParseJob(created.id, reservation)

    async def _release(self, reservation: UUID) -> None:
        await ledger.settle(self.sessions, self.payer.tenant_id, reservation, None)

    def _failed(self, pages: int, code: str, error: Exception | None = None) -> ParseError:
        logger.warning("parsing failed: %s", type(error).__name__ if error else code)
        trace_usage("parse", MODEL, pages, None, self.payer, error or ParseError(code))
        return ParseError(code)

    async def _download(self, result: ParsingGetResponse) -> dict[str, bytes]:
        """The figure crops. One that cannot be had is left out: the parse is already paid."""
        images = result.images_content_metadata.images if result.images_content_metadata else []
        figures: dict[str, bytes] = {}
        total = skipped = 0
        async with httpx.AsyncClient(timeout=60) as http:
            for image in images:
                url = image.presigned_url
                # Cropped tables are skipped: we already have their cells.
                if not url or image.label == "table" or not url.startswith("https://"):
                    continue
                limit = min(MAX_FIGURE_BYTES, MAX_TOTAL_BYTES - total)
                if len(figures) >= MAX_FIGURES or not (body := await _fetch(http, url, limit)):
                    skipped += 1
                    continue
                figures[image.filename] = body
                total += len(body)
        if skipped:
            logger.warning("%d figures were left out", skipped)
        return figures


async def _fetch(http: httpx.AsyncClient, url: str, limit: int) -> bytes | None:
    body = bytearray()
    try:
        async with http.stream("GET", url) as response:
            response.raise_for_status()
            async for part in response.aiter_bytes():
                body += part
                if len(body) > limit:
                    return None
    except httpx.HTTPError:
        return None
    return bytes(body)
