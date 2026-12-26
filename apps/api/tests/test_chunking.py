from ingestion.chunking import chunk_document, split_table, split_text
from ingestion.schemas import Element, ParsedDocument


def document(*elements: Element) -> ParsedDocument:
    return ParsedDocument(pages=2, elements=list(elements))


def heading(text: str, level: int = 1) -> Element:
    return Element(kind="heading", page=1, text=text, level=level)


def text(body: str, page: int = 1) -> Element:
    return Element(kind="text", page=page, text=body)


def test_chunks_stay_in_their_section_and_carry_its_path() -> None:
    pieces = chunk_document(
        document(
            heading("Returns"),
            text("Thirty days."),
            heading("Refunds", 2),
            text("Five days."),
            heading("Warranty"),
            text("Two years.", page=2),
        ),
        {},
        400,
    )

    assert [(p.heading, p.page) for p in pieces] == [
        ("Returns", 1),
        ("Returns > Refunds", 1),
        ("Warranty", 2),
    ]
    assert pieces[1].content == "Returns > Refunds\n\nFive days."


def test_editing_one_section_leaves_the_others_unchanged() -> None:
    before = document(heading("A"), text("one " * 300), heading("B"), text("two"))
    after = document(heading("A"), text("one " * 300 + "more " * 200), heading("B"), text("two"))

    old = {p.content_hash for p in chunk_document(before, {}, 100)}
    new = chunk_document(after, {}, 100)

    assert new[-1].content_hash in old


def test_tables_and_figures_are_chunks_of_their_own() -> None:
    pieces = chunk_document(
        document(
            text("Before."),
            Element(kind="table", page=1, text="|a|\n|-|\n|1|"),
            Element(kind="figure", page=1, text="Figure 1", image="figure-1.png"),
            Element(kind="figure", page=1, text=""),
        ),
        {"figure-1.png": "A router."},
        400,
    )

    assert [p.kind for p in pieces] == ["text", "table", "figure"]
    assert pieces[2].content == "Figure 1\nA router." and pieces[2].image == "figure-1.png"


def test_long_text_and_tables_are_split_under_the_limit() -> None:
    parts = list(split_text("A sentence here. " * 100, 200))
    assert len(parts) > 1 and all(len(part) <= 200 for part in parts)

    table = "\n".join(["|Plan|Price|", "|-|-|", *[f"|plan {n}|{n}|" for n in range(60)]])
    rows = list(split_table(table, 200))
    assert len(rows) > 1
    assert all(part.startswith("|Plan|Price|\n|-|-|") and len(part) <= 200 for part in rows)


def test_a_document_of_headings_only_is_still_searchable() -> None:
    pieces = chunk_document(document(heading("Contact us")), {}, 400)

    assert [p.content for p in pieces] == ["Contact us"]


def test_no_chunk_is_over_the_limit_or_holds_a_nul() -> None:
    pieces = chunk_document(
        document(
            heading("H" * 900),
            Element(kind="table", page=1, text="|a|\n|-|\n|" + "x" * 2000 + "|\n|1|"),
            text("bro\x00ken"),
        ),
        {},
        100,
    )

    assert len(pieces) > 3 and all(len(p.content) <= 400 for p in pieces)
    assert not any("\x00" in p.content for p in pieces)


def test_an_edit_near_the_start_of_a_long_section_leaves_later_chunks_alone() -> None:
    paragraphs = [f"Paragraph {n} says " + "word " * 20 for n in range(60)]
    edited = [paragraphs[0] + "and much more " * 10, *paragraphs[1:]]

    old = chunk_document(document(*[text(body) for body in paragraphs]), {}, 100)
    new = chunk_document(document(*[text(body) for body in edited]), {}, 100)

    changed = {p.content_hash for p in new} - {p.content_hash for p in old}
    assert len(new) > 10 and len(changed) <= 3
