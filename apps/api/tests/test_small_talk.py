"""What may be answered without looking anything up."""

import pytest

from assistant.graph import is_small_talk


@pytest.mark.parametrize(
    "said",
    [
        "hi",
        "Hello there!",
        "Good morning.",
        "thanks a lot",
        "Thank you so much!",
        "ok, bye",
        "How are you?",
    ],
)
def test_greetings_thanks_and_goodbyes(said: str) -> None:
    assert is_small_talk(said)


@pytest.mark.parametrize(
    "said",
    [
        "How much?",
        "hi, how long do refunds take?",
        "Do you ship to Nepal",
        "history",
        "thanks, and the price?",
        "",
        "hi " * 100,
    ],
)
def test_anything_else_is_looked_up(said: str) -> None:
    assert not is_small_talk(said)
