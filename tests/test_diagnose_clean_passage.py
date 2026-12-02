import json
import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "validation"))
import diagnose_clean_passage as study  # noqa: E402


@pytest.mark.parametrize(
    ("states", "exact", "expected"),
    [
        ({}, 0, "ineligible"),
        ({(7, True): 1}, 0, "ineligible"),
        ({(7, False): None}, 0, "weak"),
        ({(7, False): -1}, 0, "strong_demoted"),
        ({(7, False): 0}, 0, "strong_neutral"),
        ({(7, False): 1}, 0, "promoted_collateral"),
        ({(7, False): 1}, 1, "exact"),
    ],
)
def test_stage(states, exact, expected):
    assert study.stage(states, (7, False), exact) == expected


def test_stage_partitions_and_missingness():
    observed = Counter(ineligible=1, weak=2, strong_neutral=3, exact=1)
    result = study.aggregate(observed, 9)
    assert [
        result[k] for k in ("observed", "eligible", "strong", "promoted", "exact")
    ] == [7, 6, 4, 1, 1]
    assert result["missing"] == 2
    assert study.aggregate(Counter(), 1)["missing"] == 1
    with pytest.raises(ValueError):
        study.aggregate(observed, 6)


def test_replay_checks_the_blind_coordinates(tmp_path, monkeypatch):
    inputs = {"copy": "a lot", "split": "alot", "merge": "a l ot"}
    candidates = {"a lot": {}, "alot": {(1, False): 1}, "a l ot": {(3, True): 0}}
    rows = tmp_path / "input.jsonl"
    rows.write_bytes(
        "".join(
            json.dumps({"id": key, "text": text}) + "\n" for key, text in inputs.items()
        ).encode()
    )
    study.write_json(
        tmp_path / "keys.json",
        [
            {"id": key, "work": "one", "arm": arm, "target": target}
            for key, arm, target in (
                ("copy", "clean", None),
                ("split", "split", 1),
                ("merge", "merge", 3),
            )
        ],
    )
    witness = {
        "input_sha256": study.file_sha256(rows),
        "rows": [
            {"id": key, "edits": [[1, False]] if key == "split" else []}
            for key in inputs
        ],
    }
    prediction = tmp_path / "prediction.json"
    study.write_json(prediction, witness)
    results = {
        "sample": 2,
        "input_sha256": witness["input_sha256"],
        "private_predictions_sha256": study.file_sha256(prediction),
        "groups": {
            arm: {
                "works": 1,
                "exact": exact,
                "target_selected": exact,
                "target_with_collateral": 0,
            }
            for arm, exact in (("split", 1), ("merge", 0))
        },
    }
    monkeypatch.setattr(study, "score_candidates", lambda text, *_: candidates[text])
    report = study.diagnose(tmp_path, results, None, None, None)
    assert report["directions"]["split"]["exact"] == 1
    assert report["directions"]["merge"]["terminal_stages"]["strong_neutral"] == 1

    # Updating the witness hash still cannot authorize a different edit at replay.
    witness["rows"][1]["edits"] = [[2, False]]
    prediction.write_text(json.dumps(witness), encoding="utf-8")
    results["private_predictions_sha256"] = study.file_sha256(prediction)
    with pytest.raises(ValueError, match="differs from candidate evidence"):
        study.diagnose(tmp_path, results, None, None, None)
