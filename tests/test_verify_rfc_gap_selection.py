"""Planted lexical, budget, and provenance controls for the independent verifier."""

import json
from pathlib import Path

import pytest


@pytest.fixture
def experiment(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "validation"))
    import verify_rfc_gap_selection

    return verify_rfc_gap_selection


def corpus_bytes(*documents):
    return b"\n".join(
        json.dumps({"id": f"rfc{i}", "text": text}).encode()
        for i, text in enumerate(documents)
    )


def test_recounts_distinct_runs_and_separates_punctuation(experiment):
    corpus = corpus_bytes(
        "scope work flow scope work flow",
        "scope\twork flow scope work flow",
        "scope, work flow",
        "scope workflow. workflow end",
    )
    grams = {"scope work flow", "scope workflow", "workflow end", "flow scope workflow"}
    assert experiment.recount(corpus, grams, (4, 3)) == {
        "scope work flow": 1,
        "scope workflow": 1,
        "workflow end": 1,
    }
    with pytest.raises(ValueError, match="distinct"):
        experiment.recount(corpus, grams, (4, 4))


def test_independent_contexts_and_tiers_for_both_directions(experiment):
    from verify_ranked_gaps import Gap

    unspaced = "scope workflow end"
    spaced = "scope work flow end"
    split, merge = (Gap(0, 10, 9, present, 1, 20, 0) for present in (False, True))
    query = experiment.contexts(unspaced, split)
    assert (
        experiment.contexts(spaced, merge)
        == query
        == {
            "left": ("scope", "scope workflow", "scope work flow"),
            "right": ("end", "workflow end", "work flow end"),
        }
    )
    frequency = {"scope work flow": 3, "workflow end": 3}
    assert experiment.evidence_for(split, query, frequency) == (
        [0, 10, "left", 0, 3],
        1,
    )
    assert experiment.evidence_for(merge, query, frequency)[1] == -1
    frequency["workflow end"] = 4
    assert experiment.evidence_for(merge, query, frequency) == (
        [0, 10, "right", 4, 0],
        1,
    )
    frequency["work flow end"] = 4
    assert experiment.evidence_for(merge, query, frequency)[1] == 0
    assert experiment.evidence_for(split, {}, frequency) == ([0, 10, None, 0, 0], 0)
    inode = Gap(0, 4, 3, False, 1, 20, 0)
    assert experiment.contexts("ab_workflow c", inode) == {}


def test_quotas_hold_without_matching_the_selected_coordinates(experiment):
    from verify_ranked_gaps import Gap

    high_singleton = Gap(0, 1, 1, False, 1, 49, 0)
    low_singleton = Gap(1, 1, 1, False, 1, 18, 0)
    multi = Gap(2, 1, 1, False, 1, 39, 0)
    multi2 = Gap(2, 2, 2, False, 1, 38, 0)
    gaps = [high_singleton, multi, multi2, low_singleton]
    queries = dict.fromkeys(gaps, {})
    queries[low_singleton] = {"right": ("c", "ab c", "a b c")}
    queries[multi2] = {"right": ("d", "abc d", "ab c d")}
    witness, picks, tiers, groups = experiment.choose(
        gaps, queries, {"a b c": 2, "ab c d": 2}, 2
    )
    assert witness["local"] == witness["allocation"] == [[0, 1], [2, 1]]
    assert witness["rfc"] == [[2, 2], [1, 1]]
    assert (
        experiment.exposure(picks["rfc"], tiers, groups)["singleton"]["promoted"] == 1
    )
    witness, picks, _, _ = experiment.choose(gaps, queries, {}, 5)
    assert witness["matched_feasible"] is False
    assert not any(picks.values())


def test_score_rejects_false_evidence_and_bad_allocations(experiment):
    from verify_ranked_gaps import Gap

    left = Gap(0, 1, 1, False, 1, 29, 0)
    right = Gap(0, 2, 2, False, 1, 19, 0)
    rows = [("abc", "ab c", "same"), ("z", "z", "same"), ("w", "w", "other")]
    candidates = [{1: left, 2: right}, {}, {}]
    queries = {left: {}, right: {"left": ("d", "d abc", "d ab c")}}
    frequency = {"d ab c": 2}
    witness = {
        "requested": 1,
        "matched_feasible": True,
        "evidence": [[0, 1, None, 0, 0], [0, 2, "left", 0, 2]],
        "local": [[0, 1]],
        "rfc": [[0, 2]],
        "allocation": [[0, 1]],
    }
    result = experiment.score_side(
        rows, candidates, [left, right], witness, queries, frequency, 1, {0}
    )
    matched = result["matched"]
    assert matched["rfc"]["totals"]["exact_repairs"] == 1
    assert matched["local"]["totals"]["introduced_correct_gap_errors"] == 1
    assert matched["rfc_vs_allocation"]["new_exact_repairs"] == 1
    assert matched["overlap_sensitivity"]["flagged_rows"]["rows"] == 1
    assert matched["overlap_sensitivity"]["flagged_source_groups"]["rows"] == 2
    assert matched["overlap_sensitivity"]["other_source_groups"]["rows"] == 1
    assert (
        experiment.score_side(
            rows, candidates, [left, right], witness, queries, frequency, 1, None
        )["matched"]["overlap_sensitivity"]
        is None
    )
    for field, bad_value in (
        ("allocation", [[0, 2]]),
        ("evidence", [[0, 1, None, 0, 0], [0, 2, "left", 0, 3]]),
    ):
        with pytest.raises(ValueError, match="witness differs"):
            experiment.score_side(
                rows,
                candidates,
                [left, right],
                {**witness, field: bad_value},
                queries,
                frequency,
                1,
                set(),
            )


def test_decision_requires_each_comparator(experiment):
    def arm(repairs, harm, changed):
        return {
            "by_initial_wrong_units": {"one": {"exact_repairs": repairs}},
            "totals": {
                "net_exact_vs_unchanged": repairs - harm,
                "introduced_correct_gap_errors": harm,
                "lines_changed": changed,
            },
        }

    corrupt = {
        "local": arm(2, 1, 5),
        "allocation": arm(2, 2, 5),
        "rfc": arm(3, 1, 5),
        "rfc_vs_local": {"lost_exact_repairs": 1},
        "rfc_vs_allocation": {"lost_exact_repairs": 0},
    }
    clean = {"local": arm(0, 5, 4), "allocation": arm(0, 5, 3), "rfc": arm(0, 5, 3)}
    sides = {
        "corrupt": {"matched_feasible": True, "matched": corrupt},
        "clean": {"matched_feasible": True, "matched": clean},
    }
    assert experiment.decision(sides)["status"] == "PASS"
    assert experiment.decision(sides)["lost_exact_repairs"] == {
        "local": 1,
        "allocation": 0,
    }
    clean["rfc"]["totals"]["lines_changed"] = 4
    assert experiment.decision(sides)["status"] == "FAIL"
    sides["clean"]["matched_feasible"] = False
    assert experiment.decision(sides)["status"] == "INFEASIBLE"


def test_overlap_requires_matching_receipt_and_reconciles_source_counts(experiment):
    acl = [("a", "a", "shared"), ("b", "b", "shared"), ("c", "c", "distinct")]
    detail = {
        "full_window": {"corrupt": [0], "clean": [1]},
        "eight_tokens": {"corrupt": [], "clean": [2]},
    }
    raw = json.dumps({"version": 1, "acl_vs_rfc": detail}).encode()
    public = {
        "version": 1,
        "private_sha256": experiment.sha(raw),
        "acl_vs_rfc": {
            "full_window": {
                "sides_by_input": {"corrupt": 1, "clean": 1},
                "rows": 2,
                "source_files": 1,
            },
            "eight_tokens": {
                "sides_by_input": {"corrupt": 0, "clean": 1},
                "rows": 1,
                "source_files": 1,
            },
        },
    }
    assert experiment.overlap_indices(raw, public, acl) == {0, 1, 2}
    with pytest.raises(ValueError, match="digest"):
        experiment.overlap_indices(raw + b" ", public, acl)
    public["acl_vs_rfc"]["full_window"]["source_files"] += 1
    with pytest.raises(ValueError, match="source"):
        experiment.overlap_indices(raw, public, acl)
