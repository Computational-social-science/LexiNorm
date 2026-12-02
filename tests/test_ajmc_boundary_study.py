from copy import deepcopy

import pytest

from validation import ajmc_boundary_study as study

LINE = "work_0001_2"
PAGE = "work_0001"
TEXT = "before John Smith"
GT = {PAGE: {LINE: TEXT}}
PNGS = {LINE: "a" * 40}
REF = {
    "line": LINE,
    "start": 7,
    "end": len(TEXT),
    "observed": "John Smith",
    "reading": "John Smith",
    "status": "equal",
    "png_git_blob": PNGS[LINE],
}


def locator_output(status, start=0):
    return {
        "status": status,
        "candidates": (
            [{"line": LINE, "start": start, "end": len(TEXT)}]
            if status == "unique"
            else []
        ),
    }


def occurrence(baseline="no_match", wrong="no_match"):
    return {
        "page": PAGE,
        "document": 1,
        "mention": 2,
        "observed": "John Smith",
        "source_start": 7,
        "correct": {
            "baseline": locator_output(baseline, start=7),
            "right_only": locator_output(
                "unique", start=7 if baseline == "unique" else 0
            ),
        },
        "wrong": {
            "baseline": locator_output(wrong),
            "right_only": locator_output(wrong),
        },
    }


def test_context_can_correct_boundary_that_last_word_misses():
    result = study.score_occurrence(occurrence(), TEXT, REF, GT, PNGS)
    assert result["arms"] == {
        "unchanged": {"coordinate": (LINE, 0, 17), "outcome": "wrong_interval"},
        "last_word": {"coordinate": (LINE, 12, 17), "outcome": "wrong_interval"},
        "context": {"coordinate": (LINE, 7, 17), "outcome": "exact"},
    }


@pytest.mark.parametrize(
    "baseline,wrong,outcome",
    [("unique", "no_match", "exact"), ("unique", "unique", "wrong_page")],
)
def test_preserve_baseline_issuance_and_wrong_page_disqualification(
    baseline, wrong, outcome
):
    result = study.score_occurrence(occurrence(baseline, wrong), TEXT, REF, GT, PNGS)
    assert {a["outcome"] for a in result["arms"].values()} == {outcome}
    assert len({a["coordinate"] for a in result["arms"].values()}) == 1


def test_independent_enumerator_rejects_mutated_trim(monkeypatch):
    monkeypatch.setattr(study, "trim", lambda before, line, lo, hi: (lo, hi))
    with pytest.raises(ValueError, match="independent suffix"):
        study.audited_projections("it comes before ", TEXT, 0, len(TEXT))


@pytest.mark.parametrize(
    "mutation", [{"start": 8}, {"status": "different"}, {"png_git_blob": "other"}]
)
def test_reject_unbound_reference_coordinates_and_claims(mutation):
    with pytest.raises(ValueError, match="pinned source"):
        study.score_occurrence(occurrence(), TEXT, {**REF, **mutation}, GT, PNGS)


def test_unresolved_reference_cannot_become_a_distinct_exact_match():
    unknown = {
        "observed": REF["observed"],
        "status": "unresolved",
        **dict.fromkeys(("line", "start", "end", "reading", "png_git_blob")),
    }
    result = study.score_occurrence(occurrence(), TEXT, unknown, GT, PNGS)
    summary = study.frame_summary([result])
    assert summary["verified_physical_intervals"] == 0
    assert summary["counts"]["context"]["unresolved"]["unresolved"] == 1


def test_repeated_intervals_need_agreement_for_distinct_repair_credit():
    first = study.score_occurrence(occurrence(), TEXT, REF, GT, PNGS)
    second = deepcopy(first)
    second["identity"] = PAGE, 2, 2
    second["arms"]["context"] = first["arms"]["unchanged"]
    summary = study.frame_summary([first, second])
    assert summary["occurrences"] == 2
    assert summary["verified_physical_intervals"] == 1
    assert summary["counts"]["context"]["equal"]["exact"] == 1
    assert summary["distinct_counts"]["context"]["equal"]["mixed"] == 1
    assert summary["distinct_paired"]["unchanged_to_context"]["gained"] == []
    assert summary["disagreements"][0]["arms"] == ["context"]


def test_known_noisy_interval_pair_required_even_when_other_numeric_gates_pass():
    first = study.score_occurrence(occurrence(), TEXT, REF, GT, PNGS)
    training = study.frame_summary([first])
    gate = study.evaluate_gate(training, study.frame_summary([]))
    assert gate["training_net_exact_gain"]
    assert gate["training_beats_last_word"]
    assert gate["primary"] == "FAIL"
    assert gate["left_context_attribution"] == "FAIL"


def test_selected_training_frame_includes_even_surface_equal_fallbacks():
    base = occurrence("unique")
    added = occurrence()
    added["mention"] = 3
    packet = {
        "version": 1,
        "ocr_commit": "git",
        "training_blob": "blob",
        "rows": [{**REF, "page": PAGE, "document": 1, "mention": 3}],
    }
    sources = {(PAGE, 1, 2): (base, TEXT), (PAGE, 1, 3): (added, TEXT)}
    assert set(study.load_references("training", packet, sources, packet)) == {
        (PAGE, 1, 3)
    }
    with pytest.raises(ValueError, match="full registered occurrence set"):
        study.load_references("training", {**packet, "rows": []}, sources, packet)
