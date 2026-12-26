import pytest
from tests import pdfs

from ingestion.limits import MAX_BYTES, RejectedFile, page_count


def test_a_pdf_is_accepted_and_counted() -> None:
    assert page_count(pdfs.pages(3)) == 3


@pytest.mark.parametrize(
    ("data", "why"),
    [
        (b"hello", "only PDF"),
        (b"%PDF-" + b"0" * MAX_BYTES, "20 MB"),
        (b"%PDF-1.7 broken", "damaged"),
        (pdfs.locked(), "password"),
        (pdfs.pages(501), "1 to 500 pages"),
    ],
    ids=["not-a-pdf", "too-big", "damaged", "locked", "too-long"],
)
def test_bad_files_are_refused(data: bytes, why: str) -> None:
    with pytest.raises(RejectedFile, match=why):
        page_count(data)
