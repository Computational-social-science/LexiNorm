import importlib
from pathlib import Path

import pytest


@pytest.fixture
def assessor(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "validation"))
    return importlib.import_module("lexinorm_acl_assessment")


def test_exactness_groups_preservation_and_nonspace_regression(assessor):
    rows = [("ab", "a b", "same"), ("c d", "cd", "same"), ("xy", "x  y", "other")]
    outputs = [
        {
            "row": 0,
            "outputs": {
                "unique": ["a b", "ab"],
                "candidate": ["ab", "a b"],
                "term": ["a b", "ab"],
            },
        },
        {
            "row": 1,
            "outputs": {
                "unique": ["c d", "cd"],
                "candidate": ["cd", "CD"],
                "term": ["c d", "cd"],
            },
        },
        {
            "row": 2,
            "outputs": {
                "unique": ["xy", "x  y"],
                "candidate": ["x y", "x  y"],
                "term": ["xy", "x  y"],
            },
        },
    ]
    scores = assessor.score(rows, outputs)
    assert scores["source_files"] == 2
    assert scores["totals"]["candidate"] == {
        "typo_exact": 1,
        "clean_changed": 1,
        "typo_nonspace_changed": 0,
        "clean_nonspace_changed": 1,
    }
    candidate = scores["paired_vs_unique"]["candidate"].copy()
    space = candidate.pop("spacing")
    assert space["corrupt"] == {
        "eligible_rows": 3,
        "closer_rows": 2,
        "further_rows": 1,
        "tied_rows": 0,
        "unique_space_errors": 3,
        "arm_space_errors": 2,
    }
    assert space["clean"]["eligible_rows"] == 2
    assert candidate == {
        "corrupt_outputs_differ": 3,
        "corrupt_exact_gained": 1,
        "corrupt_exact_lost": 1,
        "clean_outputs_differ": 2,
        "clean_exact_gained": 1,
        "clean_exact_lost": 1,
        "corrupt_source_files_differ": 2,
        "clean_source_files_differ": 1,
    }
    assert not any(
        v for k, v in scores["paired_vs_unique"]["term"].items() if k != "spacing"
    )
    assert assessor.spacing_distance(" a bc ", "ab c") == 4
    assert assessor.spacing_distance("A", "a") is None
    outputs[0]["row"] = 2
    with pytest.raises(ValueError, match="output index"):
        assessor.score(rows, outputs)


def test_screen_preserves_row_sides_and_source_groups(assessor):
    rows = [("ab c", "a b c", "doc1"), ("xy z", "x y z", "doc1")]
    docs = [{"text": "start a b\nC now; x y z."}]
    prior = [{"typo": "ab c", "clean": "longer X Y Z passage"}]
    result = assessor.screen(rows, docs, prior)
    assert result["row_sides"] == 4
    assert result["software"] == {"sides": 2, "rows": 2, "source_files": 1}
    assert result["matched_software_documents"] == 1
    assert result["exposed_github_either_direction"]["sides"] == 2
