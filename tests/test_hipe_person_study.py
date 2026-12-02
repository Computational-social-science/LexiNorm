import json
from copy import deepcopy

import pytest

from validation import hipe_person_study as study


def test_person_selection_counts_other_coarse_spans_and_uses_source_spacing():
    input_rows = [
        ("Britain", "B-loc", False),
        ("Mr", "B-pers", True),
        (".", "I-pers", False),
        ("Washington", "I-pers", False),
        ("arrived", "O", False),
        ("Jefferson", "B-pers", False),
    ]
    assert list(study.person_spans(input_rows)) == [
        {"document": 0, "mention": 1, "observed": "Mr. Washington"},
        {"document": 0, "mention": 2, "observed": "Jefferson"},
    ]


@pytest.mark.parametrize("tags", [["I-pers"], ["B-loc", "I-pers"], ["person"]])
def test_malformed_coarse_bio_fails_closed(tags):
    with pytest.raises(ValueError, match="BIO"):
        list(study.person_spans([("token", tag, False) for tag in tags]))


def test_noise_repair_and_multiword_last_word_harm_are_separate():
    rows = [
        {
            "document": 0,
            "mention": 0,
            "observed": "Pennsylvnia",
            "reading": "Pennsylvania",
            "status": "different",
            "bbox": [0, 0, 10, 3],
        },
        {
            "document": 0,
            "mention": 1,
            "observed": "John Smith",
            "reading": "John Smith",
            "status": "equal",
            "bbox": [0, 3, 10, 3],
        },
        {
            "document": 0,
            "mention": 2,
            "observed": "Eur.",
            "reading": "Eur.",
            "status": "equal",
            "bbox": [0, 9, 10, 3],
        },
    ]

    def checker(surface):
        return surface.replace("Pennsylvnia", "Pennsylvania")

    summary = study.summarize(study.score_rows(rows, checker))
    assert summary["counts"]["checker"]["different_repaired"] == 1
    assert summary["counts"]["checker"]["repair_rate"] == 1
    assert summary["counts"]["last_word"]["clean_harm"] == 1
    assert summary["by_shape"]["single"]["last_word"]["exact_retained"] == 1
    assert summary["by_shape"]["multi"]["last_word"]["clean_harm"] == 1


def test_no_eligible_noisy_reference_leaves_repair_rate_undefined():
    summary = study.summarize([])
    assert summary["occurrences"] == 0
    assert summary["counts"]["checker"]["naturally_different"] == 0
    assert summary["counts"]["checker"]["repair_rate"] is None


def build_case(monkeypatch):
    article = (
        "freshly harvested apricots delight guests retired musicians composed "
        "another sonata winter sunlight brightened mountain ridges"
    )

    def make_row(index, word):
        tag = {0: "B-loc", 2: "B-pers", 5: "B-pers", 6: "I-pers"}.get(index, "O")
        return "\t".join([word, tag, *(["_"] * 8)])

    tsv = "\n".join(
        [
            study.issue.HEADER,
            study.issue.DOCUMENT + study.issue.ITEM,
            *(make_row(i, word) for i, word in enumerate(article.split())),
        ]
    ).encode()
    monkeypatch.setattr(study.issue, "HIPE_BLOB", study.issue.git_blob(tsv))
    link = study.issue.run(
        tsv, {"1": article.encode(), "2": b"x", "3": b"y", "4": b"z"}
    )
    link_raw = json.dumps(link).encode()
    packet = {
        "version": 1,
        "hipe_git_blob": study.issue.HIPE_BLOB,
        "item": study.issue.ITEM,
        "page": "1",
        "page_link_sha256_lf": study.digest(link_raw),
        "page_image_sha256": "0" * 64,
        "dimensions": [100, 50],
        "primary_reference_sha256_lf": "1" * 64,
        "second_reference_sha256_lf": "2" * 64,
        "total_coarse_person": 2,
        "rows": [
            {
                "document": 0,
                "mention": 1,
                "observed": "apricots",
                "status": "different",
                "reading": "apricot",
                "bbox": [2, 3, 5, 6],
                "reader_agreement": "agree",
            },
            {
                "document": 0,
                "mention": 2,
                "observed": "retired musicians",
                "status": "equal",
                "reading": "retired musicians",
                "bbox": [3, 2, 4, 5],
                "reader_agreement": "agree",
            },
        ],
    }
    return tsv, link, link_raw, packet


def test_fixed_reference_end_to_end_on_constructed_sources(monkeypatch):
    tsv, _, link, packet = build_case(monkeypatch)

    def checker(surface):
        return surface.removesuffix("s") if surface == "apricots" else surface

    result = study.run(tsv, json.dumps(packet).encode(), link, checker, {})
    assert result["total_coarse_person"] == result["occurrences"] == 2
    assert result["resolved_distinct_boxes"] == 2
    assert result["counts"]["checker"]["different_repaired"] == 1
    assert result["counts"]["copy"]["different_unchanged"] == 1
    assert result["counts"]["last_word"]["clean_harm"] == 1
    assert result["gate"]["status"] == "PASS"


@pytest.mark.parametrize(
    "change",
    [
        {"observed": "other"},
        {"bbox": [99, 1, 2, 3]},
        {"reader_agreement": "unresolved"},
    ],
)
def test_inconsistent_frozen_witness_rejected(monkeypatch, change):
    tsv, _, link, packet = build_case(monkeypatch)
    packet["rows"][0].update(change)
    with pytest.raises(ValueError, match="reference|witness"):
        study.run(tsv, json.dumps(packet).encode(), link, str, {})


def test_mutated_fingerprint_page_assignments_fail_closed(monkeypatch):
    tsv, record, _, packet = build_case(monkeypatch)
    forged = deepcopy(record)
    forged["matches"][0]["pages"] = ["3"]
    link = json.dumps(forged).encode()
    packet["page_link_sha256_lf"] = study.digest(link)
    with pytest.raises(ValueError, match="held page"):
        study.run(tsv, json.dumps(packet).encode(), link, str, {})


@pytest.mark.parametrize(
    "clean,noisy,harmed,repaired,status",
    [
        (0, 0, 0, 0, "INDETERMINATE"),
        (0, 1, 0, 1, "INDETERMINATE"),
        (3, 0, 0, 0, "INDETERMINATE"),
        (3, 0, 1, 0, "FAIL"),
        (0, 1, 0, 0, "FAIL"),
        (3, 1, 1, 1, "FAIL"),
        (3, 1, 0, 1, "PASS"),
    ],
)
def test_checker_gate_requires_observed_repair_and_clean_preservation(
    clean, noisy, harmed, repaired, status
):
    counts = {
        "checker": {
            "exact_retained": clean - harmed,
            "clean_harm": harmed,
            "naturally_different": noisy,
            "different_repaired": repaired,
            "unresolved": 2,
        }
    }
    assert study.checker_gate(counts) == {
        "status": status,
        "resolved_clean": clean,
        "resolved_noisy": noisy,
        "clean_harmed": harmed,
        "noisy_repaired": repaired,
        "unresolved": 2,
    }


def test_extension_consumes_global_second_document_and_its_linked_page(monkeypatch):
    tsv, _, _, packet = build_case(monkeypatch)
    article = " ".join(study.issue.first_item_tokens(tsv))
    header, document, *body = tsv.decode().splitlines()
    initial_row = "\t".join(["initial", *(["O"] * 9)])
    records = [
        header,
        document,
        initial_row,
        study.issue.DOCUMENT + study.issue.EXTENSION_ITEM,
        *body,
    ]
    for i in range(3):
        records.extend(
            [study.issue.DOCUMENT + study.issue.GAZETTE + str(i), initial_row]
        )
    raw = "\n".join(records).encode()
    monkeypatch.setattr(study.issue, "HIPE_BLOB", study.issue.git_blob(raw))
    item = study.issue.EXTENSION_ITEM
    page = "2"
    link = study.issue.run(
        raw, {"1": b"x", page: article.encode(), "3": b"y", "4": b"z"}, item
    )
    link_raw = json.dumps(link).encode()
    packet.update(
        item=item,
        page=page,
        hipe_git_blob=study.issue.HIPE_BLOB,
        page_link_sha256_lf=study.digest(link_raw),
    )
    for row in packet["rows"]:
        row["document"] = 1
    result = study.run(raw, json.dumps(packet).encode(), link_raw, str, {}, item)
    assert result["bindings"]["item"] == item
    assert result["bindings"]["page"] == page
    assert all(row["document"] == 1 for row in result["rows"])
    packet["rows"][0]["document"] = 0
    with pytest.raises(ValueError, match="capped BIO sequence"):
        study.run(raw, json.dumps(packet).encode(), link_raw, str, {}, item)
