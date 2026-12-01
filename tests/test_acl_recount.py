import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def oracle(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "validation"))
    return importlib.import_module("verify_acl_assessment")


@pytest.fixture
def sample(oracle):
    rows = [
        ("one two", "onetwo", "group A"),
        (" abc", "a bc", "group A"),
        ("ix", "i x", "group B"),
    ]
    result = []
    for index, (unique, anchored, term) in enumerate(
        [
            (("one two", "onetwo"), ("onetwo", "onetwo"), ("onetwo", "one  two")),
            (("a bc", "ab c"), ("a bc", "a bc"), ("xyz", "abc")),
            (("bad", "i x"), ("i x", "i x"), ("ix", "i x")),
        ]
    ):
        result.append(
            {
                "row": index,
                "input_sha256": oracle.row_sha(rows[index]),
                "outputs": {
                    "unique": list(unique),
                    "candidate": list(anchored),
                    "term": list(term),
                },
            }
        )
    return rows, result


def test_independent_scoring_tracks_spacing_and_source_group(oracle, sample):
    rows, trace = sample
    result = oracle.calculate(rows, trace)
    assert result["rows"] == 3 and result["source_files"] == 2
    term = result["paired_vs_unique"]["term"]
    assert (term["corrupt_exact_gained"], term["corrupt_exact_lost"]) == (1, 1)
    assert term["corrupt_source_files_differ"] == 2
    assert term["clean_outputs_differ"] == 2 and term["clean_source_files_differ"] == 1
    assert term["spacing"]["corrupt"] == {
        "eligible_rows": 1,
        "closer_rows": 1,
        "further_rows": 0,
        "tied_rows": 0,
        "unique_space_errors": 1,
        "arm_space_errors": 0,
    }
    assert term["spacing"]["clean"] == {
        "eligible_rows": 3,
        "closer_rows": 1,
        "further_rows": 1,
        "tied_rows": 1,
        "unique_space_errors": 2,
        "arm_space_errors": 3,
    }


def test_bad_trace_or_summary_rejected(oracle, sample):
    rows, trace = sample
    freeze = b'{"schema":"lexinorm-software-context-freeze-v1","input_documents":10}'
    screen = {
        "freeze_sha256_lf": oracle.lf_sha(freeze),
        "reservation_sha256_lf": oracle.RESERVATION_SHA,
        "overlap": {
            "row_sides": 6,
            "matched_software_documents": 0,
            "software": {"sides": 0, "rows": 0, "source_files": 0},
            "exposed_github_either_direction": {
                "sides": 0,
                "rows": 0,
                "source_files": 0,
            },
        },
    }
    trace_raw = json.dumps(trace).encode()
    result = {
        **screen,
        "trace_sha256": oracle.sha(trace_raw),
        "version": "lexinorm-acl-software-assessment-v1",
        "scores": oracle.calculate(rows, trace),
    }
    check = oracle.verify(rows, freeze, screen, trace_raw, result)
    assert check["arm_outputs"] == 18
    assert check["input_transition"]["candidate"]["initially_wrong_became_exact"] == 3
    with pytest.raises(ValueError, match="earlier overlap screen"):
        oracle.verify(rows, freeze, screen, trace_raw + b"\n", result)
    term = result["scores"]["paired_vs_unique"]["term"]
    term["spacing"]["corrupt"]["arm_space_errors"] = 5
    with pytest.raises(ValueError, match="independent output scoring"):
        oracle.verify(rows, freeze, screen, trace_raw, result)
    trace[0]["input_sha256"] = trace[1]["input_sha256"]
    with pytest.raises(ValueError, match="identity or arms"):
        oracle.calculate(rows, trace)
    trace[0]["input_sha256"] = oracle.row_sha(rows[0])
    trace[-1]["outputs"].pop("term")
    with pytest.raises(ValueError, match="identity or arms"):
        oracle.calculate(rows, trace)


def test_spacing_metric_keeps_gaps_and_space_multiplicity(oracle):
    target = oracle.gaps("much  ado")
    assert oracle.spacing_errors(" much ado ", target) == 3
    assert oracle.spacing_errors("much\t ado", oracle.gaps("much\tado")) == 1
    assert oracle.spacing_errors("mu ch  ado", target) == 1


def test_transition_tracks_true_repair_and_loss_of_an_exact_input(oracle):
    rows = [
        ("a b", "a b", "A"),
        ("a b", "a b", "B"),
        ("ab", "a b", "C"),
        ("ab", "a b", "D"),
    ]
    trace = []
    for i, output in enumerate(("a b", "ab", "a b", "ab")):
        trace.append(
            {
                "row": i,
                "input_sha256": oracle.row_sha(rows[i]),
                "outputs": {arm: [output, "a b"] for arm in oracle.ARMS},
            }
        )
    score = oracle.calculate(rows, trace)
    expected = {
        "initially_exact_stayed_exact": 1,
        "initially_exact_lost": 1,
        "initially_wrong_became_exact": 1,
        "initially_wrong_stayed_wrong": 1,
    }
    assert oracle.input_transitions(rows, trace, score) == dict.fromkeys(
        oracle.ARMS, expected
    )
    score["totals"]["term"]["typo_exact"] = 3
    with pytest.raises(ValueError, match="transitions disagree"):
        oracle.input_transitions(rows, trace, score)
