"""The chat page and the loader: the built files of apps/widget, and each assistant's page.

A page is the built template with how one assistant looks filled in. It is kept in file
storage under a name made from its content, so a changed look or a new build writes a new
one and never serves an old one. Storage being down does not take the widget down.
"""

import asyncio
import json
import logging
import re
from base64 import b64encode
from collections import OrderedDict
from hashlib import sha256
from typing import Any
from uuid import UUID

from sqlmodel.ext.asyncio.session import AsyncSession

from core.config import get_settings
from core.errors import ServiceUnavailableError, StorageUnavailableError
from core.storage import get_storage
from widget import repository
from widget.schemas import Appearance
from workspaces.service import widget_look

logger = logging.getLogger(__name__)

# Pages read back from storage, so each is fetched once. The newest 200.
_pages: OrderedDict[str, str] = OrderedDict()
CACHED = 200


async def built(name: str) -> str:
    """A file from `npm run build` in apps/widget. Line endings come out as "\\n", which
    is what a browser hashes."""
    path = get_settings().widget_dist_dir / name
    try:
        return await asyncio.to_thread(path.read_text, encoding="utf-8")
    except FileNotFoundError as error:
        raise ServiceUnavailableError("the chat widget has not been built") from error


async def appearance(session: AsyncSession, assistant_id: UUID) -> Appearance:
    look = await widget_look(session, assistant_id)
    return Appearance(
        color=look.theme.primary_color,
        position=look.position,
        mode=look.theme.mode,
        corners=look.theme.corners,
        title=look.theme.title or look.name,
    )


async def page_config(session: AsyncSession, assistant_id: UUID) -> dict[str, Any]:
    look = await widget_look(session, assistant_id)
    return {
        **(await appearance(session, assistant_id)).model_dump(exclude={"position"}),
        "greeting": look.greeting,
        "suggestions": look.theme.suggestions,
        "origins": await repository.origins(session, assistant_id),
    }


async def chat_page(assistant_id: UUID, config: dict[str, Any]) -> str:
    """Call with no transaction open: storage may be slow."""
    # "<" is escaped, so no text a business typed can end the script element it sits in.
    filled = json.dumps(config, ensure_ascii=False, sort_keys=True).replace("<", "\\u003c")
    page = (await built("embed.html")).replace("__CONFIG__", filled)
    folder = f"{get_settings().storage_prefix}/widget/{assistant_id}"
    key = f"{folder}/{sha256(page.encode()).hexdigest()[:32]}.html"
    if key in _pages:
        return _pages[key]

    storage = get_storage(get_settings())
    try:
        if await asyncio.to_thread(storage.exists, key):
            page = (await asyncio.to_thread(storage.get, key)).decode()
        else:
            await asyncio.to_thread(storage.delete_folder, folder)  # the ones it replaces
            await asyncio.to_thread(storage.put, key, page.encode())
    except (StorageUnavailableError, OSError) as error:
        logger.warning("chat page not stored: %s", type(error).__name__)
        return page
    _pages[key] = page
    if len(_pages) > CACHED:
        _pages.popitem(last=False)
    return page


def content_policy(page: str, origins: list[str]) -> str:
    """Only the page's own script and style run, and only the listed websites frame it."""

    def allowed(tag: str) -> str:
        found = re.search(rf"<{tag}>(.*?)</{tag}>", page, re.DOTALL)
        digest = sha256((found[1] if found else "").encode()).digest()
        return f"'sha256-{b64encode(digest).decode()}'"

    return "; ".join(
        (
            "default-src 'none'",
            f"script-src {allowed('script')}",
            f"style-src {allowed('style')}",
            "connect-src 'self'",
            "base-uri 'none'",
            "form-action 'none'",
            f"frame-ancestors {' '.join(origins) or chr(39) + 'none' + chr(39)}",
        )
    )
