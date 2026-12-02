from pathlib import Path

import pytest

from spelling_checker.gap_model import Gap, ScoredGap


@pytest.fixture
def study(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "validation"))
    import clean_census_matched

    return clean_census_matched


def test_beneficial_endorsement_at_matched_budget(study):
    cases = [
        study.Case("a", "abcd", "ab cd", 2, ()),
        study.Case("b", "efgh", "ef gh", 2, ((2, False),)),
        study.Case("c", "ijkl", "ij kl", 2, ()),
    ]
    # The local first choice is on a multiple-candidate row, and the allocation
    # first choice is the wrong coordinate on a singleton row.
    pool = [(0, 1, False), (2, 1, False), (1, 2, False), (0, 2, False)]
    report = study.comparison(cases, "split", pool, [(1, 2, False)], 9)
    assert report["edit_budget"] == 1
    assert report["endorsement"]["exact"] == 1
    assert report["endorsement"]["correct_gaps_damaged"] == 0
    for control in report["controls"].values():
        assert control["totals"]["exact"] == 0
        assert control["totals"]["correct_gaps_damaged"] == 1
        assert control["endorsement_only_exact_repairs"] == 1
    assert report["controls"]["allocation"]["singleton_edits"] == 1
    assert report["controls"]["local"]["singleton_edits"] == 0


def test_lost_repair_and_correct_target_with_collateral(study):
    cases = [
        study.Case("a", "ab cd", "abcd", 2, ()),
        study.Case("b", "ef gh", "efgh", 2, ()),
    ]
    pool = [(0, 2, True), (1, 2, True), (1, 1, False)]
    endorsed = [(1, 2, True), (1, 1, False)]
    report = study.comparison(cases, "merge", pool, endorsed, 6)
    assert report["endorsement"]["target_selected"] == 1
    assert report["endorsement"]["target_with_collateral"] == 1
    assert report["endorsement"]["exact"] == 0
    assert report["controls"]["local"]["control_only_exact_repairs"] == 2
    assert report["controls"]["allocation"]["control_only_exact_repairs"] == 0


def test_zero_budget_does_not_create_matched_benefit(study):
    clean = [study.Case("a", "ab cd", "ab cd", None, ())]
    report = study.comparison(clean, "clean", [(0, 2, True)], [], 3)
    assert report["edit_budget"] == 0
    assert report["controls"] is None
    assert report["endorsement"]["works_altered"] == 0


def test_mismatch_in_frozen_coordinate_fails(study, monkeypatch):
    class Ranker:
        def rank(self, text, spans):
            return [ScoredGap(Gap(2, False), 1, 25, 0)]

    monkeypatch.setattr(study, "flank_evidence", lambda *_: ("right", 0, 2))
    cases = [study.Case("a", "abcd", "ab cd", 2, ((1, False),))]
    with pytest.raises(ValueError, match="blind outputs"):
        study.native_choices(cases, Ranker(), lambda _: [], None)
    with pytest.raises(ValueError, match="outside native"):
        study.matched([(0, 2, False)], [(0, 2, True)])
