"""Refuse a bad upload before any work is spent on it."""

import threading

import pypdfium2

MAX_BYTES = 20 * 1024 * 1024  # the same limits as the table's checks
MAX_PAGES = 500
PDFIUM = threading.Lock()  # held around every use of the library


class RejectedFile(Exception):
    """The message is safe to show to the person who uploaded."""


def page_count(data: bytes) -> int:
    """Check that this is a PDF we accept, and count its pages."""
    if len(data) > MAX_BYTES:
        raise RejectedFile("the file is larger than 20 MB")
    if not data.startswith(b"%PDF-"):
        raise RejectedFile("only PDF files are accepted")
    with PDFIUM:
        try:
            document = pypdfium2.PdfDocument(data)
        except pypdfium2.PdfiumError as error:
            raise RejectedFile("the PDF is damaged or password protected") from error
        try:
            pages = len(document)
        finally:
            document.close()
    if not 1 <= pages <= MAX_PAGES:
        raise RejectedFile(f"a PDF needs 1 to {MAX_PAGES} pages")
    return pages
