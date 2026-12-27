"""The word limit becomes a token limit the provider understands."""

import pytest
from pydantic import ValidationError

from workspaces.schemas import Tuning


def test_the_token_limit_leaves_room_for_words_and_reasoning() -> None:
    assert Tuning().max_output_tokens == 300 * 4 + 2048
    assert Tuning(max_answer_words=1500, effort="high").max_output_tokens == 10096


def test_the_shortest_answer_limit_is_fifteen_words() -> None:
    assert Tuning(max_answer_words=15).max_output_tokens == 15 * 4 + 2048
    with pytest.raises(ValidationError):
        Tuning(max_answer_words=14)
