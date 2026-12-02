import json

import pytest

from validation.ajmc_context_study import ARMS, checked_mentions, counts
from validation.ajmc_dev_coordinate_check import digest_lf, score
from validation.ajmc_span_locator import DOCUMENT, HEADER, fingerprint

PAGE = "work_0001"
WRONG = "work_0002"
LINE = PAGE + "_5"
DUPLICATE = PAGE + "_6"
LINES = {PAGE: {LINE: "Pindar Mina", DUPLICATE: "Pindar Ella"}}
IMAGES = {LINE: "A" * 40, DUPLICATE: "B" * 40}
BINDINGS = {
    "development_blob": "blob",
    "development_disjoint_page_inventory": {"ocr_commit": "commit"},
}


def encode(value):
    return json.dumps(value).encode() + b"\n"


def unique(line, start, end, reading):
    return {
        "status": "unique",
        "reading": reading,
        "candidates": [{"line": line, "start": start, "end": end}],
    }


def inputs():
    missing = {"status": "no_match", "reading": None, "candidates": []}
    raw = (
        "\n".join(
            (
                HEADER,
                DOCUMENT + PAGE,
                *(
                    "\t".join((word, "B-pers", *("_",) * 8))
                    for word in ("Pinder", "Mina", "Ella")
                ),
            )
        )
    ).encode()
    assignments = {PAGE: WRONG}
    source = []
    for original, _ in checked_mentions(raw, assignments):
        source.append(
            {
                **original,
                "wrong_page": WRONG,
                "correct": dict.fromkeys(ARMS, missing),
                "wrong": dict.fromkeys(ARMS, missing),
            }
        )
    source[0]["correct"].update(
        crossline=unique(LINE, 0, 6, "Pindar"),
        right_only=unique(DUPLICATE, 0, 6, "Pindar"),
    )
    source[1]["correct"]["baseline"] = unique(LINE, 7, 11, "Mina")
    source[1]["wrong"]["baseline"] = unique(WRONG + "_1", 0, 4, "Mina")
    source[2]["correct"]["baseline"] = unique(DUPLICATE, 7, 11, "Ella")
    report = {
        "version": 1,
        "bindings": BINDINGS,
        "frames": {
            "development": {
                "wrong_page_assignments": assignments,
                "checked_mention_digests": [fingerprint(row) for row in source],
                "total": {arm: counts(source, arm) for arm in ARMS},
            },
        },
    }
    ref = {
        "version": 1,
        "page": PAGE,
        "development_blob": "blob",
        "ocr_commit": "commit",
        "total_annotated_people": 3,
        "rows": [
            {
                "document": 0,
                "mention": 0,
                "status": "different",
                "line": LINE,
                "start": 0,
                "end": 6,
                "observed": "Pinder",
                "reading": "Pindar",
                "png_git_blob": IMAGES[LINE],
            },
            {
                "document": 0,
                "mention": 1,
                "status": "equal",
                "line": LINE,
                "start": 7,
                "end": 11,
                "observed": "Mina",
                "reading": "Mina",
                "png_git_blob": IMAGES[LINE],
            },
            {"document": 0, "mention": 2, "status": "unresolved", "observed": "Ella"},
        ],
    }
    return report, source, ref, (raw, LINES, assignments)


def run(report, source, reference, frame):
    return score(encode(report), source, encode(reference), BINDINGS, frame, IMAGES)


def test_literal_same_spelling_at_wrong_interval_is_wrong_coordinate():
    result = run(*inputs())
    assert result["denominators"] == {"equal": 1, "different": 1, "unresolved": 1}
    assert result["exact_among_different"] == {
        "baseline": 0.0,
        "crossline": 1.0,
        "right_only": 0.0,
    }
    assert result["by_arm"]["right_only"]["different"]["wrong_coordinate"] == 1
    assert result["by_arm"]["baseline"]["equal"]["disqualified_wrong_page"] == 1
    assert result["by_arm"]["baseline"]["unresolved"]["unverified_coordinate"] == 1
    assert result["by_arm"]["baseline"]["unresolved"]["wrong_coordinate"] == 0


@pytest.mark.parametrize(
    ("field", "value"), [("end", 5), ("reading", "Pindor"), ("png_git_blob", "wrong")]
)
def test_reference_rejects_incorrect_coordinates_and_image_binding(field, value):
    report, source, ref, frame = inputs()
    ref["rows"][0][field] = value
    with pytest.raises(ValueError, match="Reference interval"):
        run(report, source, ref, frame)


def test_no_resolved_ocr_error_has_null_recall():
    report, source, ref, frame = inputs()
    ref["rows"][0]["status"] = "unresolved"
    result = run(report, source, ref, frame)
    assert result["exact_among_different"] == dict.fromkeys(ARMS)
    assert result["denominators"]["different"] == 0


def test_census_cannot_omit_or_reorder_mentions():
    report, source, ref, frame = inputs()
    ref["rows"].reverse()
    with pytest.raises(ValueError, match="ordered person census"):
        run(report, source, ref, frame)
    ref["rows"].pop()
    with pytest.raises(ValueError, match="cover the first"):
        run(report, source, ref, frame)


def test_tampered_private_coordinate_fails_report_digest_check():
    report, source, ref, frame = inputs()
    source[0]["correct"]["crossline"]["candidates"][0]["end"] += 1
    with pytest.raises(ValueError, match="ledger differs from checked mention digests"):
        run(report, source, ref, frame)


def test_tampered_public_totals_fail_ledger_recount():
    report, source, ref, frame = inputs()
    report["frames"]["development"]["total"]["crossline"]["mentions"] += 1
    with pytest.raises(ValueError, match="aggregate counts"):
        run(report, source, ref, frame)


def test_reference_and_report_hashes_are_bound_even_after_lf_conversion():
    report, source, ref, frame = inputs()
    result = run(report, source, ref, frame)
    assert result["bindings"] == {
        "report_sha256_lf": digest_lf(encode(report).replace(b"\n", b"\r\n")),
        "reference_sha256_lf": digest_lf(encode(ref)),
    }
