import pytest

from validation import hipe_issue_locator as locator

FIRST = "freshly harvested apricots delight guests"
SECOND = "retired musicians composed another sonata"
THIRD = "winter sunlight brightened mountain ridges"
ARTICLE = f"{FIRST} {SECOND} {THIRD}"


def pages(**patch):
    return {**dict.fromkeys(locator.PAGES, "unrelated"), **patch}


def test_unique_page_accepts_exactly_three_exclusive_different_blocks():
    report = locator.compare(ARTICLE, pages(**{"2": f"prefix {ARTICLE} tail"}))
    assert report["candidate_page"] == "2"
    assert report["exclusive_by_page"] == {"1": 0, "2": 3, "3": 0, "4": 0}
    assert report["shared"] == report["missed"] == 0
    assert report["matches"] == [
        {"block_ordinal": number, "pages": ["2"]} for number in range(3)
    ]


def test_any_second_exclusive_page_blocks_acceptance():
    extra = "research agreements often require clearance"
    report = locator.compare(f"{ARTICLE} {extra}", pages(**{"2": ARTICLE, "3": extra}))
    assert report["exclusive_by_page"] == {"1": 0, "2": 3, "3": 1, "4": 0}
    assert report["candidate_page"] is None


def test_shared_blocks_are_not_counted_as_page_exclusive():
    report = locator.compare(ARTICLE, pages(**{"1": ARTICLE, "4": ARTICLE}))
    assert report["shared"] == 3
    assert report["missed"] == 0
    assert report["candidate_page"] is None


def test_no_matches_and_duplicate_fingerprints_keep_original_ordinals():
    report = locator.compare(f"a b c d e {FIRST} {FIRST} {THIRD}", pages())
    assert report["informative_distinct_blocks"] == 2
    assert report["missed"] == 2
    assert report["candidate_page"] is None
    assert report["matches"] == [
        {"block_ordinal": 1, "pages": []},
        {"block_ordinal": 3, "pages": []},
    ]


def test_unicode_normalization_and_casefold_apply_before_blocking():
    report = locator.compare(
        f"ＦＲＥＳＨＬＹ harvested apricots delight guests {SECOND} {THIRD}",
        pages(**{"1": ARTICLE.upper()}),
    )
    assert report["candidate_page"] == "1"
    assert locator.normalized("Straße_A—９") == ["strasse", "a", "9"]


def tsv(document=locator.ITEM):
    token_row = "\t".join(("Token", *("ignored" for _ in range(9))))
    return (
        f"{locator.HEADER}\r\n{locator.DOCUMENT}{document}\r\n"
        f"{token_row}\r\n\r\n{locator.DOCUMENT}another\r\n"
        "a malformed second item is outside this inspection\r\n"
    ).encode("utf-8-sig")


def test_rejects_a_corrupted_tsv_before_token_comparison():
    with pytest.raises(ValueError, match="pinned Git blob"):
        locator.run(tsv(), {key: value.encode() for key, value in pages().items()})


def test_rejects_an_unexpected_first_item_even_if_its_blob_is_pinned(monkeypatch):
    raw = tsv("wrong")
    monkeypatch.setattr(locator, "HIPE_BLOB", locator.git_blob(raw))
    with pytest.raises(ValueError, match="first HIPE document"):
        locator.run(raw, {key: value.encode() for key, value in pages().items()})


def test_only_first_item_token_column_is_available():
    assert locator.first_item_tokens(tsv()) == ["Token"]


def test_rejects_missing_or_wordless_pages():
    partial = pages()
    del partial["3"]
    with pytest.raises(ValueError, match="All four"):
        locator.compare(ARTICLE, partial)
    with pytest.raises(ValueError, match="lacks OCR tokens"):
        locator.compare(ARTICLE, pages(**{"2": " \n!_ "}))


def extension_fixture(monkeypatch, following=("B-pers", "I-pers")):
    def body(identifier, text, tags=()):
        tags = dict(enumerate(tags))
        rows = [
            "\t".join([word, tags.get(index, "O"), *(["_"] * 8)])
            for index, word in enumerate(text.split())
        ]
        return [locator.DOCUMENT + identifier, *rows]

    lines = [locator.HEADER]
    lines += body(locator.ITEM, FIRST)
    lines += body(locator.EXTENSION_ITEM, ARTICLE, following)
    # Tokens and labels beyond the selected item must not enter the census.
    for index in range(3):
        lines += body(locator.GAZETTE + f"fake{index}", FIRST, ("wrong",))
    raw = "\n".join(lines).encode()
    monkeypatch.setattr(locator, "HIPE_BLOB", locator.git_blob(raw))
    return raw


def test_extension_label_selection_and_linkage(monkeypatch):
    raw = extension_fixture(monkeypatch)
    selection = locator.select_gazette(raw)
    assert selection["candidate_items_in_title_after_first"] == 4
    assert selection["selected"] == locator.EXTENSION_ITEM
    assert selection["examined_in_order"] == [
        {"item": locator.EXTENSION_ITEM, "coarse_people": 1, "multirow_in_first_16": 1}
    ]
    issue = {key: value.encode() for key, value in pages(**{"3": ARTICLE}).items()}
    result = locator.run(raw, issue, locator.EXTENSION_ITEM)
    assert (result["item"], result["document"], result["candidate_page"]) == (
        locator.EXTENSION_ITEM,
        1,
        "3",
    )
    legacy = locator.run(raw, issue)
    assert legacy == locator.run(raw, issue, locator.ITEM)
    assert "document" not in legacy


def test_extension_requires_bio_selection_even_if_registered(monkeypatch):
    raw = extension_fixture(monkeypatch, ("B-pers", "O"))
    with pytest.raises(ValueError, match="Invalid literal coarse BIO"):
        locator.item_tokens(raw, locator.EXTENSION_ITEM)
