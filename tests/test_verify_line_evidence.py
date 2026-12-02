"""Planted references for the independent line-evidence verifier."""

from copy import deepcopy

import pytest
from verify_line_evidence import CORPUS_SHA, calculate, measure, score_arm

TRACE_SHA = "test-fixture"


def candidates(offset_states, strong):
    return {
        "protected": [],
        "outputs": {},
        "gaps": [
            (
                [
                    offset,
                    present,
                    1,
                    0 if present else strong[offset],
                    strong[offset] if present else 0,
                ]
                if offset in strong
                else [offset, present, 0, 0, 0]
            )
            for offset, present in offset_states
        ],
    }


def fixture():
    rows = [
        ("abcd", "a b cd", "source-A"),
        ("efgh", "efgh", "source-A"),
        ("ijkl", "ijkl", "source-B"),
    ]
    closed = [(1, False), (2, False), (3, False)]
    ranked = {
        "version": 1,
        "corpus_sha256": CORPUS_SHA,
        "rows": [
            {
                "index": 0,
                "source": "source-A",
                "corrupt": candidates(closed, {1: 18, 2: 18}),
                "clean": candidates([(1, True), (3, True), (5, False)], {1: 18, 3: 18}),
            },
            {
                "index": 1,
                "source": "source-A",
                "corrupt": candidates(closed, {1: 26}),
                "clean": candidates(closed, {}),
            },
            {
                "index": 2,
                "source": "source-B",
                "corrupt": candidates(closed, {1: 20}),
                "clean": candidates(closed, {}),
            },
        ],
    }
    clean = [[0, 1], [0, 3]]
    pair = [[0, 1], [0, 2]]
    singletons = [[1, 1], [2, 1]]
    witness = {
        "version": 1,
        "ranked_trace_sha256": TRACE_SHA,
        "sides": {
            "corrupt": {
                "requested": 2,
                "matched_feasible": True,
                "local": {"natural": singletons + pair, "matched": singletons},
                "line": {"natural": pair, "matched": pair},
            },
            "clean": {
                "requested": 2,
                "matched_feasible": True,
                "local": {"natural": clean, "matched": clean},
                "line": {"natural": clean, "matched": clean},
            },
        },
    }
    return rows, ranked, witness


def test_matched_comparison_preserves_known_lines_and_repairs_both_gaps():
    report = calculate(*fixture(), TRACE_SHA, {"corrupt": 2, "clean": 2})
    matched = report["sides"]["corrupt"]["matched"]
    assert report["development_gate"]["status"] == "PASS"
    assert matched["local"]["totals"]["edits_issued"] == 2
    assert matched["line"]["totals"]["edits_issued"] == 2
    assert matched["local"]["totals"]["lines_changed"] == 2
    assert matched["local"]["totals"]["introduced_correct_gap_errors"] == 2
    assert matched["line"]["totals"]["introduced_correct_gap_errors"] == 0
    assert matched["line"]["totals"]["exact_repairs"] == 1
    assert (
        matched["line"]["by_initial_wrong_units"]["multiple"]["resolved_wrong_gaps"]
        == 2
    )
    assert matched["line_vs_local"]["sources_with_fewer_correct_gap_errors"] == 2
    assert matched["line_vs_local"]["exact_line_gains"] == 3
    assert matched["line_vs_local"]["new_exact_repairs"] == 1


def test_wrong_reference_alignment_fails_gate():
    rows, ranked, witness = fixture()
    rows[0] = ("abcd", "abcd", rows[0][2])
    # Supply the corresponding unchanged clean-input offsets for this control.
    ranked["rows"][0]["clean"] = deepcopy(ranked["rows"][0]["corrupt"])
    clean = [[0, 1], [0, 2]]
    for policy in ("local", "line"):
        witness["sides"]["clean"][policy] = {"natural": clean, "matched": clean}
    result = calculate(rows, ranked, witness, TRACE_SHA, {"corrupt": 2, "clean": 2})
    assert result["development_gate"]["status"] == "FAIL"
    assert (
        result["development_gate"]["criteria"]["positive_exact_line_net_vs_unchanged"]
        is False
    )


def test_undersupply_yields_no_matched_claim():
    rows, ranked, witness = fixture()
    clean = witness["sides"]["clean"]
    clean["requested"] = 3
    clean["matched_feasible"] = False
    result = calculate(rows, ranked, witness, TRACE_SHA, {"corrupt": 2, "clean": 3})
    assert result["development_gate"] == {"status": "INFEASIBLE", "criteria": None}
    assert result["sides"]["clean"]["matched"] is None
    assert result["sides"]["clean"]["natural"]["line"]["totals"]["edits_issued"] == 2
    assert result["sides"]["corrupt"]["matched"] is not None


@pytest.mark.parametrize(
    "coords", [[[0, 2], [0, 1]], [[0, 1], [0, 1]], [[0, 1], [False, 2]]]
)
def test_selection_tamper_fails_even_when_count_matches(coords):
    rows, ranked, witness = fixture()
    witness["sides"]["corrupt"]["line"]["matched"] = coords
    with pytest.raises(ValueError, match="Ranked selection differs"):
        calculate(rows, ranked, witness, TRACE_SHA, {"corrupt": 2, "clean": 2})


def test_repeated_spaces_distinguish_partial_change_from_correct_gap_error():
    partial = measure("abcd", "ab cd", "ab  cd", 1)
    assert partial["initially_wrong_gaps"] == 1
    assert partial["initially_wrong_units"] == 2
    assert partial["partially_repaired_wrong_gaps"] == 1
    assert partial["repaired_units"] == 1
    assert partial["resolved_wrong_gaps"] == 0
    assert partial["introduced_correct_gap_errors"] == 0
    worse = measure("ab cd", "abcd", "ab  cd", 1)
    assert worse["damaged_units"] == 1
    assert worse["introduced_correct_gap_errors"] == 0


def test_two_spaces_required_at_one_position_enter_multiple_unit_stratum():
    report, _ = score_arm([("abcd", "ab  cd", "source-A")], [{}], [])
    strata = report["by_initial_wrong_units"]
    assert strata["one"]["rows"] == 0
    assert strata["multiple"]["initially_wrong_gaps"] == 1
    assert strata["multiple"]["initially_wrong_units"] == 2


def test_nonspace_change_invalidates_witness():
    with pytest.raises(ValueError, match="Non-space streams differ"):
        measure("abcd", "ab ef", "ab cd", 1)
