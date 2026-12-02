import pytest

from validation.ajmc_span_locator import (
    DOCUMENT,
    HEADER,
    TOKEN,
    anchors,
    evaluate,
    locate,
)

PAGE = "work_0001"
WRONG = "work_0002"


def row(token, tag="O", qid="_", misc="_"):
    return "\t".join((token, tag, "_", "_", "_", "_", "_", qid, "_", misc))


def train(*docs):
    records = [HEADER]
    for page, tokens in docs:
        records.extend([DOCUMENT + page, *tokens])
    return "\n".join(records).encode()


def entity(surface="Aristole", qid="Q7"):
    return [
        row("The"),
        row("reader"),
        row(surface, "B-pers", qid),
        row("here"),
        row("agrees"),
    ]


def probe(bodies, wrong=None, source=None):
    docs = train((PAGE, source or entity()), (WRONG, [row("Note")]))
    report, private = evaluate(
        docs,
        {PAGE: bodies, WRONG: wrong or {"w": "Other text entirely"}},
        {"training": "fixture"},
    )
    return report, private["mentions"][0]


def test_different_focal_length_unknown_to_the_matcher():
    page = {"a": "The reader Aristotle here agrees"}
    pub, first = probe(page)
    _, second = probe(page, source=entity("totally different", "Q314"))
    assert pub["gate"]["status"] == "PASS"
    assert pub["total"]["provisional_changed"] == 1
    assert pub["total"]["provisional_single_literal_qid"] == 1
    assert first["correct"] == second["correct"]
    assert first["nel_lit_ids"] != second["nel_lit_ids"]
    assert first["correct"]["reading"] == "Aristotle"
    assert not any(name in str(pub) for name in ("Aristotle", "Aristole", "Q7"))


def test_exact_unicode_multiple_tokens_and_spacing():
    source = [
        row("Près"),
        row("de", misc="NoSpaceAfter"),
        row(":", misc="NoSpaceAfter"),
        row("Évrard", "B-pers", "Q123"),
        row("Dupont", "I-pers", "Q456", "NoSpaceAfter"),
        row(","),
        row("alors"),
    ]
    pub, occurrence = probe({"a": "Près de:Évrard\u00a0 Dupont, alors"}, source=source)
    assert occurrence["observed"] == "Évrard Dupont"
    assert occurrence["correct"]["reading"] == "Évrard\u00a0 Dupont"
    assert occurrence["nel_lit_ids"] == ["Q123", "Q456"]
    assert pub["total"]["single_literal_qid"] == 0


def test_multiple_matches_even_within_the_same_line():
    text = "The reader Thomas here agrees"
    pub, mention = probe({"a": text + ". " + text})
    assert mention["correct"]["status"] == "ambiguous"
    assert pub["gate"]["status"] == "FAIL"
    # The first left pair and the second right pair also bound exactly eight tokens.
    assert len(mention["correct"]["candidates"]) == 3


def test_wrong_page_dual_match_is_excluded():
    pub, mention = probe(
        {"a": "The reader Aristotle here agrees"},
        {"w": "The reader Aristole here agrees"},
    )
    assert mention["wrong"]["status"] == "unique"
    assert pub["total"]["dual_unique"] == 1
    assert pub["total"]["provisional_changed"] == 0
    assert pub["gate"]["status"] == "FAIL"


def test_cannot_match_across_lines_or_exceed_eight_tokens():
    context = (("The", "reader"), ("here", "agrees"))
    assert (
        locate(context, {"a": "The reader", "b": "Aristotle here agrees"})["status"]
        == "no_match"
    )
    for size, status in ((1, "unique"), (8, "unique"), (9, "no_match")):
        joined = "The reader " + "word " * size + "here agrees"
        assert locate(context, {"a": joined})["status"] == status


def test_missing_strong_anchors_and_lexical_boundary():
    _, occurrence = probe(
        {"a": "The reader Aristotle here agrees"}, source=entity()[1:]
    )
    assert occurrence["correct"]["status"] == "insufficient"
    for sentence, word in (
        ("a ? name yes now", "name"),
        ("the old surname is here", "name"),
    ):
        start = sentence.index(word)
        assert anchors(list(TOKEN.finditer(sentence)), start, start + len(word)) is None


def test_duplicate_page_records_have_separate_ordinals_and_fingerprints():
    docs = train((PAGE, entity()), (PAGE, entity()), (WRONG, [row("Note")]))
    lines = {PAGE: {"a": "The reader Aristotle here agrees"}, WRONG: {"w": "Note"}}
    public, private = evaluate(docs, lines, {})
    assert [(m["document"], m["mention"]) for m in private["mentions"]] == [
        (0, 0),
        (1, 0),
    ]
    assert public["pages"][PAGE]["mentions"] == 2
    assert len(set(public["mention_digests"])) == 2


def test_orphan_mention_fails_instead_of_becoming_repair_evidence():
    with pytest.raises(ValueError, match="orphaned"):
        probe(
            {"a": "The reader Aristotle here agrees"},
            source=[row("Aristole", "I-pers")],
        )
