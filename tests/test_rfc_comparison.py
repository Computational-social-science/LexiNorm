import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def comparison(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "validation"))
    return importlib.import_module("verify_rfc_comparison")


def test_overlap_counts_both_sides_and_flags_long_primary_quote(comparison):
    cases = [
        {
            "id": "a",
            "clean": "one two THREE four five six seven eight",
            "typo": "one twothree",
        },
        {"id": "b", "clean": "two three", "typo": "too tree"},
    ]
    corpus = json.dumps(
        {
            "id": "rfc8000",
            "text": "Stone two three. ONE TWO\nthree-four five six seven eight.",
        }
    ).encode()
    overlap = comparison.scan_windows(cases, corpus, ["a", "b"])
    assert overlap["windows_checked"] == 4
    assert overlap["matched_cases"] == 2 and overlap["matched_documents"] == 1
    assert [row["words"] for row in overlap["matched_sides"]] == [8, 2]
    assert overlap["primary_possible_quotation_ids"] == ["a"]


def test_projection_checks_text_side_multiplicity_and_order(comparison):
    ref = {"a": {"typo": "a note book", "clean": "a notebook"}}
    q = {
        "id": "a",
        "side": "clean",
        "text": "a notebook",
        "start": 2,
        "end": 10,
        "first": "note",
        "second": "book",
        "veto": False,
    }
    old = {"queries": [q]}
    assert comparison.proposal_parity(ref, old, {"queries": [{**q, "veto": True}]}) == 1
    for new in ([], [q, q], [{**q, "side": "typo"}], [{**q, "end": 9}]):
        with pytest.raises(ValueError):
            comparison.proposal_parity(ref, old, {"queries": new})
