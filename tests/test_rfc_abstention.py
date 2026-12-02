"""Known positive, adverse, and abstaining cases for the matched replay."""

import copy
from pathlib import Path

import pytest


@pytest.fixture
def study(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "validation"))
    import lexinorm_rfc_abstention

    return lexinorm_rfc_abstention


def fixtures(study, targets, promoted):
    from verify_ranked_gaps import read_gaps

    rows = [("abc", target, str(i)) for i, target in enumerate(targets)]
    gaps = [[1, False, 1, 30, 0], [2, False, 0, 0, 0]], [
        [1, False, 0, 0, 0],
        [2, False, 1, 22, 0],
    ]
    records = [
        {
            side: {"gaps": gap_list, "protected": [], "outputs": {}}
            for side in study.BUDGETS
        }
        for gap_list in gaps
    ]
    candidates = [
        {gap.offset: gap for gap in read_gaps(i, row[0], records[i]["corrupt"])}
        for i, row in enumerate(rows)
    ]
    witness = {"evidence": [[0, 1, None, 0, 0], [1, 2, "left", 0, promoted]]}
    verified, _ = study.score_arm(rows, candidates, [(1, 2)] if promoted else [])
    return (
        rows,
        records,
        witness,
        {"promoted_only_diagnostic": verified, "matched": None},
    )


@pytest.mark.parametrize(
    "targets, verdict",
    [
        (("abc", "ab c"), "PASS"),
        (("a bc", "abc"), "FAIL"),
    ],
)
def test_matched_endorsement_changes_the_gate(study, targets, verdict):
    rows, records, witness, prior = fixtures(study, targets, 2)
    result = study.score_side(rows, records, witness, prior, "corrupt")
    clean_inputs = fixtures(study, ("abc", "abc"), 2)
    clean = study.score_side(*clean_inputs, "clean")
    assert result["requested_edits"] == 1
    assert result["prior_diagnostic_exact_replay"]
    assert result["issued_by_anomaly_group"]["allocation"] == {
        "singleton": 1,
        "multiple": 0,
    }
    assert study.decision({"corrupt": result, "clean": clean})["status"] == verdict
    comparison = result["matched"]["endorsement_vs_local"]
    assert comparison["control_only_one_edit_repairs"] == (verdict == "FAIL")
    assert comparison["same_selected_coordinates"] is False


def test_zero_issuance_and_diagnostic_mismatch(study):
    inputs = fixtures(study, ("abc", "abc"), 0)
    result = study.score_side(*inputs, "corrupt")
    assert result["requested_edits"] == 0 and result["matched"] is None
    assert study.decision({"corrupt": result, "clean": result})["criteria"] is None
    damaged = copy.deepcopy(inputs[3])
    damaged["promoted_only_diagnostic"]["totals"]["lines_changed"] = 1
    with pytest.raises(ValueError, match="verified diagnostic"):
        study.score_side(*inputs[:3], damaged, "corrupt")


def test_allocation_matches_each_observed_group(study):
    from verify_ranked_gaps import Gap

    strong = [
        Gap(row, offset, offset, False, 1, support, 0)
        for row, offset, support in [(0, 1, 30), (1, 1, 27), (1, 2, 25), (2, 1, 20)]
    ]
    witness = {
        (0, 1): [0, 1, None, 0, 0],
        (1, 1): [1, 1, None, 0, 0],
        (1, 2): [1, 2, "right", 0, 3],
        (2, 1): [2, 1, "left", 1, 3],
    }
    picks, counts = study.select(strong, witness)
    assert picks["endorsement"] == [(1, 2), (2, 1)]
    assert picks["allocation"] == [(0, 1), (1, 1)]
    assert (
        counts["endorsement"] == counts["allocation"] == {"singleton": 1, "multiple": 1}
    )
    reversed_space = Gap(0, 1, 1, True, 1, 0, 30)
    assert study.promotes(reversed_space, [0, 1, "left", 2, 0])
    assert not study.promotes(reversed_space, [0, 1, "left", 1, 0])
