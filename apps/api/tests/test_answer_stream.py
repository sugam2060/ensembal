"""What a visitor sees while the answer is still being written."""

from uuid import uuid4

from assistant import memory
from assistant.schemas import Turn
from assistant.stream import AnswerStream
from retrieval.service import Passage


def passage() -> Passage:
    return Passage(uuid4(), "guide.pdf", 1, "", "text", "Refunds take a week.", None, 1, 1, 0.9)


def shown(pieces: list[str], *, searching: bool = False) -> list[str]:
    out: list[str] = []
    stream = AnswerStream(out.append, [passage()])
    stream.start()
    for piece in pieces:
        stream.feed(piece)
    stream.finish(searching=searching)
    return out


LONG = "Refunds are paid to the card you used, and they take about a week to arrive. " * 3


def test_split_anywhere_gives_the_checked_text() -> None:
    text = f"{LONG}See the policy [1] and [9]. Use `items[0]` in code [1, 7]."
    expected = f"{LONG}See the policy [1] and. Use `items[0]` in code [1]."
    for size in (1, 2, 3, 7, 50, len(text)):
        pieces = [text[i : i + size] for i in range(0, len(text), size)]
        assert "".join(shown(pieces)) == expected, size


def test_an_unreal_citation_is_never_shown_even_for_a_moment() -> None:
    out = shown([*LONG, "x ", "[", "9", "]", " end"])
    assert not any("[9" in "".join(out[: i + 1]) for i in range(len(out)))


def test_a_short_preamble_before_another_search_is_never_shown() -> None:
    assert shown(["Let me search for that."], searching=True) == []


def test_a_short_answer_arrives_when_it_is_complete() -> None:
    assert shown(["A week [1]."]) == ["A week [1]."]


def test_history_is_the_last_six_messages_cut_short_without_old_marks() -> None:
    turns = [Turn("user", f"q{i}") for i in range(7)]
    turns.append(Turn("assistant", "A week [1][2]. " + "y" * 2000))

    kept = memory.recent(turns)

    assert [t.text for t in kept[:-1]] == ["q2", "q3", "q4", "q5", "q6"]
    assert kept[-1].text.startswith("A week. y") and len(kept[-1].text) <= memory.TURN_CHARS
