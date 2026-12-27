"""Turns the model's text, as it arrives, into what is safe to show a visitor.

Held back: the start of each model call, in case it is only "let me search"; a reference
mark or code span that is not closed yet; and every reference mark.
"""

import re
from collections.abc import Callable

from assistant.graph import strip_marks

HOLD = 150
# Brackets and spaces at the end: the next piece may still belong to the same mark.
UNFINISHED = re.compile(r"(?:\s|[\[【][^\[\]【】]{0,40}[\]】]?)+$")


class AnswerStream:
    def __init__(self, emit: Callable[[str], None]) -> None:
        self.emit = emit
        self.text = ""
        self.sent = ""

    def start(self) -> None:
        self.text, self.sent = "", ""

    def feed(self, piece: str) -> None:
        self.text += piece
        if not self.sent and len(self.text) <= HOLD:
            return
        ready = self.text
        if ready.count("`") % 2:
            ready = ready[: ready.rfind("`")]
        self._show(UNFINISHED.sub("", ready))

    def finish(self, *, searching: bool) -> None:
        """The call is over. A preamble to another search that was never shown stays so."""
        if self.sent or not searching:
            self._show(self.text)

    def _show(self, ready: str) -> None:
        cleaned = strip_marks(ready)
        if cleaned.startswith(self.sent) and len(cleaned) > len(self.sent):
            self.emit(cleaned[len(self.sent) :])
            self.sent = cleaned
