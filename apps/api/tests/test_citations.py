"""Every citation form a model writes is checked against what was retrieved."""

from uuid import uuid4

import pytest

from assistant.graph import cite
from retrieval.service import Passage


@pytest.mark.parametrize(
    ("written", "shown", "cited"),
    [
        ("A [1-3].", "A [1][2].", [1, 2]),
        ("A [ 2 ] and [source 1].", "A [2] and [1].", [1, 2]),
        ("A【9】 and [7–9].", "A and.", []),
        ("Use `items[0]` [1].", "Use `items[0]` [1].", [1]),
    ],
)
def test_every_form_of_citation_is_checked(written: str, shown: str, cited: list[int]) -> None:
    passage = Passage(uuid4(), "t", 1, None, "text", "c", None, 1, None, 1.0)

    text, citations = cite(written, [passage, passage])

    assert text == shown and [c.number for c in citations] == cited
