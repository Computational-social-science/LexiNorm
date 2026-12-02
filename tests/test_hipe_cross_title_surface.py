import hashlib
import json
from copy import deepcopy

import pytest

from validation import hipe_cross_title_surface as suite
from validation import hipe_issue_locator as issue

ITEM = "sn11111111-1800-01-09-a-i0003"
TITLE = "sn11111111"
IMAGE = b"mock original archival image bytes"


def evidence(monkeypatch):
    tokens = [
        ("John", "B-pers", "_"),
        ("Burns", "I-pers", "_"),
        ("rather", "O", "_"),
        ("strongly", "O", "_"),
        ("recommended", "O", "_"),
        ("Milam", "B-pers", "_"),
        ("for", "O", "_"),
        ("addressing", "O", "_"),
        ("several", "O", "_"),
        ("approaching", "O", "_"),
        ("May", "B-pers", "Partial"),
        ("obligations", "O", "_"),
        ("alongside", "O", "_"),
        ("members", "O", "_"),
        ("elsewhere", "O", "_"),
    ]
    source = [issue.HEADER, issue.DOCUMENT + ITEM]
    source += [
        "\t".join([token, tag] + ["_"] * 7 + [misc]) for token, tag, misc in tokens
    ]
    tsv = ("\n".join(source) + "\n").encode()
    monkeypatch.setattr(issue, "HIPE_BLOB", issue.git_blob(tsv))
    frame = {
        "selected_title_ids": [TITLE, "sn22222222"],
        "titles": [
            {
                "title": TITLE,
                "selected": {
                    "item": ITEM,
                    "document": 0,
                    "cap_omitted": 0,
                    "coarse_people": 3,
                    "mentions": [
                        {"mention": 0, "start": 0, "end": 2},
                        {"mention": 1, "start": 5, "end": 6},
                        {"mention": 2, "start": 10, "end": 11},
                    ],
                },
            },
            {"title": "sn22222222", "selected": None},
            {"title": "sn33333333", "selected": None},
        ],
    }
    monkeypatch.setattr(suite.frame, "run_frame", lambda tsv: frame)
    link = {
        "item": ITEM,
        "document": 0,
        "title": TITLE,
        "hipe_git_blob": issue.HIPE_BLOB,
        "status": "LINKED",
        "issue_url": "https://example.org/issue",
        "candidate_page": "5",
        "pages": [
            {
                "page": page,
                "image_url": "https://example.org/image.jp2",
                "width": 200,
                "height": 200,
                "ocr_sha256": "1" * 64,
            }
            for page in ("1", "2", "3", "4", "5")
        ],
        "exclusive_by_page": {"1": 0, "2": 0, "3": 0, "4": 0, "5": 3},
        "shared": 0,
        "missed": 0,
        "informative_distinct_blocks": 3,
        "matches": [{"block_ordinal": i, "pages": ["5"]} for i in (0, 1, 2)],
    }
    packet = {
        "reader": "A",
        "item": ITEM,
        "page": "5",
        "page_image_sha256": hashlib.sha256(IMAGE).hexdigest(),
        "dimensions": [200, 200],
        "rows": [
            {
                "mention": 0,
                "status": "read",
                "reading": "John Burns",
                "bbox": [0, 0, 40, 8],
            },
            {
                "mention": 1,
                "status": "read",
                "reading": "Milan",
                "bbox": [10, 20, 20, 8],
            },
            {"mention": 2, "status": "partial"},
        ],
    }
    second = deepcopy(packet)
    second["reader"] = "B"
    return tsv, frame, link, packet, second


def invoke(data, links=None, readers=None, image=IMAGE, checker=lambda word: word):
    tsv, frame, link, one, two = data

    def encode(value):
        return json.dumps(value).encode()

    return suite.run(
        tsv,
        encode(frame),
        [encode(record) for record in ([link] if links is None else links)],
        [encode(record) for record in ([one, two] if readers is None else readers)],
        {ITEM: image},
        checker,
        {},
    )


def test_clean_and_natural_damage_with_partial_kept_in_denominator(monkeypatch):
    report = invoke(
        evidence(monkeypatch), checker=lambda word: word.replace("Milam", "Milan")
    )
    assert report["gates"] == {"acquisition": "PASS", "checker": "INDETERMINATE"}
    counts = report["counts"]
    assert counts["copy"] == counts["protected"]
    assert counts["checker"]["different_repaired"] == 1
    assert counts["checker"]["unresolved"] == 1
    assert counts["checker"]["paired_exact_delta_bounds"] == [0, 2]
    assert report["by_title"][1]["source"] == "no_eligible_item"
    assert len(report["by_title"]) == 2


def test_same_reading_at_different_coordinates_and_wrong_text_are_unresolved(
    monkeypatch,
):
    data = evidence(monkeypatch)
    data[4]["rows"][0]["bbox"][1] = 40
    data[4]["rows"][1]["reading"] = "Martin"
    report = invoke(data)
    assert report["gates"] == {
        "acquisition": "INDETERMINATE",
        "checker": "INDETERMINATE",
    }
    assert [row["status"] for row in report["by_title"][0]["rows"]] == [
        "different_occurrence",
        "reader_disagreement",
        "source_partial",
    ]
    assert report["counts"]["checker"]["repair_rate"] is None
    assert report["counts"]["checker"]["harm_rate"] is None


def test_missing_source_and_missing_reader_preserve_intake(monkeypatch):
    data = evidence(monkeypatch)
    missing = invoke(data, links=[], readers=[])
    assert missing["counts"]["checker"]["unresolved"] == 3
    assert missing["counts"]["checker"]["paired_exact_delta_bounds"] == [-3, 3]
    assert {row["status"] for row in missing["by_title"][0]["rows"]} == {"missing_link"}
    one_reader = invoke(data, readers=[data[3]])
    assert one_reader["by_title"][0]["rows"][0]["status"] == "missing_reader"


def test_reject_mismatched_raw_scan_and_opposing_page_evidence(monkeypatch):
    data = evidence(monkeypatch)
    with pytest.raises(ValueError, match="registered print image"):
        invoke(data, image=b"other original")
    data[2]["matches"][-1]["pages"] = ["2"]
    with pytest.raises(ValueError, match="uniquely support"):
        invoke(data)


def test_any_observed_clean_harm_fails_even_with_missingness(monkeypatch):
    report = invoke(evidence(monkeypatch), checker=str.lower)
    assert report["gates"]["checker"] == "FAIL"
    assert report["counts"]["checker"]["clean_harm"] == 1
    assert report["counts"]["checker"]["paired_exact_delta_bounds"] == [-2, 0]


@pytest.mark.parametrize(
    ("unresolved", "repairs", "expected"),
    [(0, 0, "FAIL"), (0, 1, "PASS"), (1, 0, "INDETERMINATE")],
)
def test_checker_gate_requires_complete_evidence_on_positive_claim(
    unresolved, repairs, expected
):
    report = suite.gates(
        {
            "checker": {
                "resolved_clean": 1,
                "resolved_noisy": 1,
                "unresolved": unresolved,
                "different_repaired": repairs,
                "clean_harm": 0,
            }
        },
    )
    assert report["checker"] == expected
