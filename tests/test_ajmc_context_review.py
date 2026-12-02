import json

import pytest

from validation.ajmc_context_review import report_hash, seal
from validation.ajmc_span_locator import fingerprint


def test_review_requires_exact_interval_and_detects_right_only_ambiguity():
    hit = {"line": "a_01_3", "start": 0, "end": 4}
    row = {
        "page": "a_01",
        "correct": {
            "crossline": {"status": "unique", "candidates": [hit]},
            "right_only": {"status": "ambiguous"},
        },
        "wrong": {
            "right_only": {"status": "no_match"},
            "crossline": {"status": "no_match"},
        },
    }
    selected = {**hit, "mentions": [[1, 2]], "page": "a_01"}
    base = {
        "beyond_print_cap": 0,
        "lost_baseline_provisional": 0,
        "unique_wrong_page_delta": 0,
    }
    comparison = {
        "crossline": {**base, "print_review": [selected]},
        "right_only": {**base, "print_review": []},
    }
    raw = json.dumps(
        {
            "frames": {
                "development": {
                    "checked_mention_digests": [fingerprint(row)],
                    "comparison": comparison,
                }
            }
        }
    ).encode()
    receipt = {
        **selected,
        "frame": "development",
        "arms": ["crossline"],
        "status": "confirmed",
        "observed": "Humm",
        "reference_reading": "Hume",
        "reference_start": 0,
        "reference_end": 4,
    }
    review = {"context_sha256_lf": report_hash(raw), "version": 1, "reviews": [receipt]}
    assert seal(raw, {"development": [row]}, review)["decisions"] == {
        "development": "PASS",
        "attribution": "SUPPORTED",
    }
    receipt["reference_start"] = 1
    with pytest.raises(ValueError, match="interval"):
        seal(raw, {"development": [row]}, review)
    receipt["status"] = "wrong_interval"
    assert (
        seal(raw, {"development": [row]}, review)["decisions"]["development"] == "FAIL"
    )
    review["reviews"].clear()
    with pytest.raises(ValueError, match="Missing capped"):
        seal(raw, {"development": [row]}, review)
