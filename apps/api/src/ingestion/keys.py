"""Where a document version's files live:

<app>/<account>-<id>/<assistant>-<id>/<file name>/v<number>/original.pdf

Names are for people browsing the bucket. The database holds each full key, so a rename
moves nothing.
"""

import re
from pathlib import PurePosixPath
from uuid import UUID

# Short, so that a local path stays under Windows' 260 characters.
NAME_LENGTH = 30
TITLE_LENGTH = 50


def slug(name: str, length: int) -> str:
    return re.sub(r"[^\w.-]+", "-", name)[:length].strip("-.") or "unnamed"


def original_key(
    app: str,
    account: tuple[str, UUID],
    assistant: tuple[str, UUID],
    title: str,
    document_id: UUID,
    number: int,
) -> str:
    # Two accounts or assistants may share a name: the id keeps them apart.
    folders = [
        f"{slug(name.lower(), NAME_LENGTH)}-{key.hex[:8]}" for name, key in (account, assistant)
    ]
    # Always with the document's id: a name can be cut, ignored for case by a disk, or
    # used again after a delete, and no two documents may ever share a folder.
    file = f"{slug(title, TITLE_LENGTH)}-{document_id.hex[:8]}"
    return "/".join([app, *folders, file, f"v{number}", "original.pdf"])


def parsed_folder(original: str) -> str:
    return str(PurePosixPath(original).parent / "parsed")
