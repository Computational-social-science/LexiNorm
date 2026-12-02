import json
import re

import pytest

from validation.verify_ajmc_span_locator import (
    HEADER,
    anchor_pair,
    attest,
    independently_locate,
    make_report,
    page_index,
    search,
    tokens,
    wrong_pages,
)


def row(word, tag="O", identifier="_", misc="_"):
    return "\t".join((word, tag, "_", "_", "_", "_", "_", identifier, "_", misc))


def training_document(page, *rows):
    return (
        "\n".join([HEADER, f"# hipe2022:document_id = {page}", *rows]) + "\n"
    ).encode()


def normal_source(entity, page="work_0001"):
    primary = training_document(
        page,
        row("Greek"),
        row("critic"),
        row(entity, "B-pers", "Q5|NIL"),
        row("writes"),
        row("clearly"),
    )
    return primary + training_document("work_0002", row("Control"))


def fixture_pages():
    return {
        "work_0001": {"line-a": "Greek critic Foó  de Bar writes clearly"},
        "work_0002": {"line-a": "Another line entirely"},
    }


def test_unique_changed_localization_preserves_internal_reference_whitespace():
    witness = independently_locate(normal_source("Blarr"), fixture_pages())[0]
    assert witness["correct"] == {
        "status": "unique",
        "candidates": [{"line": "line-a", "start": 13, "end": 24}],
        "reading": "Foó  de Bar",
    }
    assert witness["observed"] == "Blarr"
    assert witness["nel_lit_ids"] == ["Q5"]
    assert witness["wrong"]["status"] == "no_match"


def test_anchor_qualification_ignores_name_and_expected_entity_length():
    pages = fixture_pages()
    first = independently_locate(normal_source("Blarr"), pages)[0]
    second = independently_locate(normal_source("Completely different (guess)"), pages)[
        0
    ]
    assert first["correct"] == second["correct"]
    assert first["wrong"] == second["wrong"]
    assert first["observed"] != second["observed"]


def test_wrong_page_collision_prevents_qualification():
    pages = fixture_pages()
    pages["work_0002"]["line-a"] = "Greek critic Plato writes clearly"
    data = normal_source("Blarr")
    report = make_report(independently_locate(data, pages), pages, {})
    assert report["total"]["dual_unique"] == 1
    assert report["total"]["unique_correct_changed"] == 1
    assert report["total"]["provisional_changed"] == 0
    assert report["gate"]["status"] == "FAIL"


def test_repeated_candidates_and_line_boundaries_are_respected():
    anchors = ("Greek", "critic"), ("writes", "clearly")
    probes = {"c": "Greek critic Plato", "d": "writes clearly"}
    assert search(anchors, page_index(probes))["status"] == "no_match"
    probes["z"] = "Greek critic Plato writes clearly"
    probes["a"] = "Greek critic Socrates writes clearly"
    result = search(anchors, page_index(probes))
    assert result["status"] == "ambiguous"
    assert result["reading"] is None
    assert [item["line"] for item in result["candidates"]] == ["a", "z"]


def test_positive_span_width_is_bounded_by_eight_tokens():
    anchors = ("Greek", "critic"), ("writes", "clearly")
    for length, expected in ((0, "no_match"), (8, "unique"), (9, "no_match")):
        middle = " ".join("abcdefgh" + str(i) for i in range(length))
        lookup = page_index({str(length): f"Greek critic {middle} writes clearly"})
        assert search(anchors, lookup)["status"] == expected


def test_tokenization_and_cut_anchor():
    source = "Greek_Ⅰ critic e\u0301 Δx² ‒ [foo] \u3000 ζ"
    exact = [(m[0], *m.span()) for m in re.finditer(r"\w+|[^\w\s]", source)]
    assert list(tokens(source)) == exact
    assert anchor_pair(tuple(tokens("aa bb name cc dd")), 7, 10) is None
    assert anchor_pair(tuple(tokens("? ! name cc dd")), 4, 8) is None


def test_source_offsets_and_annotations_survive_glued_punctuation():
    data = training_document(
        "work_0001",
        row("Greek"),
        row("critic"),
        row("Oxford", "B-pers", "Q5", "NoSpaceAfter|Else"),
        row(",", "I-pers", "Q5"),
        row("writes"),
        row("clearly"),
    ) + training_document("work_0002", row("Control"))
    item = independently_locate(data, fixture_pages())[0]
    assert (item["source_start"], item["source_end"], item["observed"]) == (
        13,
        20,
        "Oxford,",
    )
    assert item["nel_lit_ids"] == ["Q5"]


def test_documents_keep_global_ordinals_and_restart_mention_number():
    data = b"".join(
        (
            normal_source("First"),
            normal_source("Excluded", "other_0042"),
            normal_source("Second"),
        )
    )
    result = independently_locate(data, fixture_pages())
    assert [(item["document"], item["mention"]) for item in result] == [(0, 0), (4, 0)]
    malformed = training_document("work_0001", row("Orphan", "I-pers"))
    with pytest.raises(ValueError, match="Orphan"):
        independently_locate(malformed, fixture_pages())


def test_controls_cycle_separately_within_work():
    keys = ("y_0002", "x_0001", "x_0004", "y_0001", "x_0003")
    assert wrong_pages(keys) == {
        "x_0001": "x_0003",
        "x_0003": "x_0004",
        "x_0004": "x_0001",
        "y_0001": "y_0002",
        "y_0002": "y_0001",
    }


def test_attestation_rejects_forged_counts_and_evidence_digest():
    pages = fixture_pages()
    training = normal_source("Blarr")
    bindings = {"frame": "fixture"}
    report = make_report(independently_locate(training, pages), pages, bindings)
    positive = attest(json.dumps(report).encode(), training, pages, bindings)
    assert positive["verified"] and positive["checked_mentions"] == 1
    assert positive["status"] == "PASS"
    for key, value in (("total", {}), ("mention_digests", ["0" * 64])):
        changed = dict(report)
        changed[key] = value
        with pytest.raises(ValueError, match=key):
            attest(json.dumps(changed).encode(), training, pages, bindings)
