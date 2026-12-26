"""The word limit becomes a token limit the provider understands."""

from workspaces.schemas import Tuning


def test_the_token_limit_leaves_room_for_words_and_reasoning() -> None:
    assert Tuning().max_output_tokens == 300 * 4 + 2048
    assert Tuning(max_answer_words=1500, effort="high").max_output_tokens == 10096
