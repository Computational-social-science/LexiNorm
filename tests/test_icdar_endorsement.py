from copy import deepcopy
from types import SimpleNamespace

import pytest
from icdar_endorsement import (
    describe_counts,
    literal_ocr,
    score_member,
    select,
    summarize,
)
from lexinorm_icdar_gaps import Alignment, empty_counts

from spelling_checker.gap_model import Gap, ScoredGap


def test_blind_selection_uses_production_rule_and_matches_issuance():
    scores = {
        "ab.cd": [
            ScoredGap(Gap(1, False), 2, 24, 0),
            ScoredGap(Gap(4, False), 2, 31, 0),
        ],
        "ef": [ScoredGap(Gap(1, False), 2, 40, 0)],
    }
    model = SimpleNamespace(rank=lambda text, _: scores[text])

    def evidence(_, _start, _end, left, _right):
        return SimpleNamespace(
            left=SimpleNamespace(closed_df=0, open_df=2 if left == "a" else 0),
            right=None,
        )

    context = SimpleNamespace(evidence=evidence)
    choices = select(list(scores), model, lambda _: (), context)
    assert choices[0] == {
        "copy": [],
        "unrestricted": [(1, False), (4, False)],
        "rfc": [(1, False)],
        "local": [],
        "allocation": [(4, False)],
    }
    assert choices[1]["local"] == [(1, False)]
    assert choices[1]["allocation"] == []


def test_gains_losses_and_unknown_at_distinct_coordinates():
    witness = Alignment("ab cd ef", "a@b cd ef", "a b cd xf")
    arms = {
        "copy": [],
        "rfc": [(1, False), (4, False), (7, False)],
        "local": [(4, False)],
        "allocation": [(1, False)],
    }
    result = score_member(witness, arms)
    by_direction = describe_counts(result["arms"]["rfc"]["insert_space"])
    assert by_direction["gains"] == 1
    assert by_direction["losses"] == 1
    assert by_direction["unscorable_edits"] == 1
    assert by_direction["initial_errors"] == by_direction["surviving_errors"] == 1
    assert by_direction["conditional_precision"] == 0.5
    assert by_direction["sensitivity_net"] == [-1, 1]
    assert all(not row["edits"] for row in result["arms"]["copy"].values())
    assert result["paired_against_controls"]["local"]["only_rfc"]["insert_space"] == {
        "gains": 1,
        "losses": 0,
        "unscorable_edits": 1,
    }
    assert (
        describe_counts(result["arms"]["copy"]["insert_space"])["conditional_precision"]
        is None
    )


@pytest.mark.parametrize("coordinates", [[(1, False), (1, False)], [(1, True)]])
def test_duplicate_or_stale_trace_rejected(coordinates):
    with pytest.raises(ValueError):
        score_member(Alignment("ab", "ab", "ab"), {"rfc": coordinates})


def test_literal_extraction_leaves_alignment_and_gold_outside_policy():
    assert literal_ocr(b"\xef\xbb\xbf[OCR_toInput]ab\r\ninvalid gold") == "ab"
    with pytest.raises(ValueError, match="original OCR"):
        literal_ocr(b"[GS_aligned]ab\nignored")


def test_zero_issuance_does_not_invent_a_matched_comparison():
    model = SimpleNamespace(rank=lambda *_: [])
    context = SimpleNamespace()
    witness = select(["ab"], model, lambda _: (), context)
    assert witness == [{"copy": [], "rfc": [], "unrestricted": []}]
    population = empty_counts()
    population["insert_space"].update(gaps=44550, scorable=35261, initial_errors=129)
    member = {"path": "fixture", "arms": dict.fromkeys(witness[0], population)}
    member["paired_against_controls"] = {}
    previous = {
        "members": [
            {"path": "fixture", "status": "scored", "counts": population, "net": "tied"}
        ],
        "eligible_subset_totals": population,
    }
    result = summarize([member], previous)
    assert result["status"] == "INDETERMINATE"
    assert result["rfc_issuance"] == 0
    assert result["criteria"]["greater_net_than_local"] is None
    assert result["criteria"]["greater_net_than_allocation"] is None
    changed = deepcopy(previous)
    changed["members"][0]["counts"]["delete_space"]["gains"] = 1
    with pytest.raises(ValueError, match="differs from prior member"):
        summarize([member], changed)
