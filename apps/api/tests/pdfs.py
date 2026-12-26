"""Sample PDFs made on the spot, so the repository holds no binary files."""

from io import BytesIO

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas


def pages(count: int) -> bytes:
    out = BytesIO()
    page = Canvas(out, pagesize=A4)
    for number in range(count):
        page.drawString(72, 72, f"page {number}")
        page.showPage()
    page.save()
    return out.getvalue()


def locked() -> bytes:
    out = BytesIO()
    page = Canvas(out, pagesize=A4, encrypt="secret")
    page.drawString(72, 72, "private")
    page.save()
    return out.getvalue()
