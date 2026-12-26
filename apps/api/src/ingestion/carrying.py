"""Parsing a new version: only the pages no earlier version had are sent and paid for."""

import asyncio
import hashlib
import json
import logging
from collections.abc import Awaitable, Callable, Sequence

from core.errors import StorageUnavailableError
from core.storage import Storage
from ingestion.keys import parsed_folder
from ingestion.pages import FINGERPRINTER, PagePlan, Source, combine, fingerprints, matches
from ingestion.schemas import ParsedDocument, ParsedFile, ParseError

logger = logging.getLogger(__name__)

# An earlier version's number and storage key.
Earlier = tuple[int, str]
# The pages to read, from 1.
ReadPages = Callable[[list[int]], Awaitable[ParsedFile]]


class Carrier:
    def __init__(self, storage: Storage, parser_version: str) -> None:
        self.storage = storage
        self.version = parser_version

    async def parse(
        self,
        key: str,
        earlier: Sequence[Earlier],
        data: bytes,
        pages: int,
        sent: bool,
        read: ReadPages,
    ) -> None:
        """Writes the parsed folder of `key`. `earlier` are older versions, newest first.

        `sent` says a job is already at the provider: it must be read with its own plan.
        """
        root = parsed_folder(key)
        plan = await asyncio.to_thread(self._saved_plan, root) if sent else None
        if plan is None:
            plan = PagePlan(parser=self.version)
            if not sent:
                plan = await asyncio.to_thread(self._plan, earlier, data)
            await asyncio.to_thread(self._save, f"{root}/pages.json", plan.model_dump_json())
        targets = [page for page in range(1, pages + 1) if page not in plan.reused]
        fresh = await read(targets) if targets else None
        await asyncio.to_thread(self._write, root, plan, dict(earlier), pages, fresh)
        logger.info("parsed %d of %d pages, the rest were known", len(targets), pages)

    def _saved_plan(self, root: str) -> PagePlan | None:
        if not self.storage.exists(f"{root}/pages.json"):
            return None
        return PagePlan.model_validate_json(self.storage.get(f"{root}/pages.json"))

    def _plan(self, earlier: Sequence[Earlier], data: bytes) -> PagePlan:
        """Each page from the newest earlier version that had it and was parsed alike."""
        plan = PagePlan(parser=self.version)
        try:
            plan.fingerprints = fingerprints(data)
        except Exception as error:  # a page the library cannot draw: parse it all
            logger.warning("pages not compared: %s", type(error).__name__)
            return plan
        for number, key in earlier:
            if len(plan.reused) == len(plan.fingerprints):
                break
            root = parsed_folder(key)
            if not self.storage.exists(f"{root}/parsed.json"):
                continue
            saved = self._saved_plan(root)
            if saved and saved.parser != self.version:
                continue
            old = self._fingerprints(key, saved)
            for page, found in matches(plan.fingerprints, old).items():
                plan.reused.setdefault(page, Source(version=number, page=found))
        return plan

    def _fingerprints(self, key: str, saved: PagePlan | None) -> list[str]:
        if saved and saved.fingerprinter == FINGERPRINTER and saved.fingerprints:
            return saved.fingerprints
        try:
            return fingerprints(self.storage.get(key))
        except StorageUnavailableError:
            raise
        except Exception as error:
            logger.warning("pages not compared: %s", type(error).__name__)
            return []

    def _write(
        self,
        root: str,
        plan: PagePlan,
        keys: dict[int, str],
        pages: int,
        fresh: ParsedFile | None,
    ) -> None:
        wanted: dict[int, set[int]] = {}
        for source in plan.reused.values():
            wanted.setdefault(source.version, set()).add(source.page)
        earlier: dict[int, ParsedFile] = {}
        described: dict[str, str] = {}
        for number, used in wanted.items():
            base = parsed_folder(keys[number])
            if not self.storage.exists(f"{base}/parsed.json"):
                raise ParseError("job_lost")  # the plan cannot be followed: start afresh
            document = ParsedDocument.model_validate_json(self.storage.get(f"{base}/parsed.json"))
            figures = {
                element.image: self.storage.get(f"{base}/{element.image}")
                for element in document.elements
                if element.image and element.page in used
            }
            earlier[number] = ParsedFile(document, figures)
            described |= self._descriptions(base, document)
        parsed = combine(pages, plan.reused, earlier, fresh)
        if not parsed.document.elements:
            raise ParseError("unreadable")
        if described:  # so that a figure seen before is not described, and paid for, again
            self._save(f"{root}/descriptions.json", json.dumps(described))
        for name, data in parsed.figures.items():
            self.storage.put(f"{root}/{name}", data)
        # Last: its presence says the folder is complete.
        self._save(f"{root}/parsed.json", parsed.document.model_dump_json())

    def _descriptions(self, base: str, document: ParsedDocument) -> dict[str, str]:
        if self.storage.exists(f"{base}/descriptions.json"):
            saved: dict[str, str] = json.loads(self.storage.get(f"{base}/descriptions.json"))
            return saved
        # As versions parsed before this kept them: one file beside each figure.
        found: dict[str, str] = {}
        for element in document.elements:
            image = f"{base}/{element.image}"
            if element.image and self.storage.exists(f"{image}.txt"):
                digest = hashlib.sha256(self.storage.get(image)).hexdigest()
                found[digest] = self.storage.get(f"{image}.txt").decode()
        return found

    def _save(self, key: str, body: str) -> None:
        self.storage.put(key, body.encode())
