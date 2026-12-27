"""The model is told to write no reference marks. Any it writes anyway are removed."""

import pytest

from assistant.graph import strip_marks


@pytest.mark.parametrize(
    ("written", "shown"),
    [
        ("A [1-3].", "A."),
        ("A [ 2 ] and [source 1].", "A and."),
        ("A【9】 and [7–9].", "A and."),
        ("Use `items[0]` [1].", "Use `items[0]`."),
    ],
)
def test_every_form_of_mark_is_removed_outside_code(written: str, shown: str) -> None:
    assert strip_marks(written) == shown
