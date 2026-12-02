import hashlib
import importlib
import json
from pathlib import Path

import pytest

from spelling_checker.gap_model import Gap, apply_gaps


@pytest.fixture
def runner(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "validation"))
    return importlib.import_module("lexinorm_line_evidence")


def test_line_witness_can_repair_or_damage_planted_line(runner):
    planted = [
        [[3, False, 1, 40, 0]],
        [[1, False, 2, 18, 0], [3, False, 1, 18, 0]],
        [[1, False, 1, 17, 0], [2, False, 1, 18, 0]],
    ]
    rows = [[runner.read_ranked_gap(gap) for gap in line] for line in planted]
    selected = runner.select_side(rows, 2)
    assert selected == {
        "requested": 2,
        "matched_feasible": True,
        "local": {
            "natural": [[0, 3], [1, 1], [1, 3], [2, 2]],
            "matched": [[0, 3], [1, 1]],
        },
        "line": {"natural": [[1, 1], [1, 3]], "matched": [[1, 1], [1, 3]]},
    }
    edits = [Gap(offset, False) for _, offset in selected["line"]["matched"]]
    repaired = apply_gaps("abcd", edits)
    assert repaired == "a bc d"
    assert repaired != "abcd"  # The same evidence damages clean input.


def test_exact_rank_ties_and_insufficient_issuance(runner):
    planted = [
        [[4, False, 1, 37, 1], [2, True, 2, 1, 37], [1, False, 1, 37, 1]],
        [[1, False, 1, 37, 1], [2, False, 3, 18, 0]],
        [[2, False, 1, 37, 1]],
    ]
    rows = [[runner.read_ranked_gap(gap) for gap in line] for line in planted]
    selected = runner.select_side(rows, 6)
    assert selected["local"]["matched"] == [
        [0, 2],
        [0, 1],
        [0, 4],
        [1, 1],
        [2, 2],
        [1, 2],
    ]
    assert selected["line"]["matched"] == [[0, 2], [0, 1], [0, 4], [1, 1], [1, 2]]
    assert selected["matched_feasible"] is False


def test_rejects_duplicate_offsets_even_if_weak(runner):
    duplicate = runner.read_ranked_gap([1, False, 0, 0, 0])
    with pytest.raises(ValueError, match="Duplicate gap offset"):
        runner.select_side([[duplicate, duplicate]], 1)


def test_frozen_adapter_keeps_sides_independent_and_does_not_overwrite(
    runner, monkeypatch, tmp_path
):
    high_scores = [[1, False, 1, 20, 0], [2, True, 1, 0, 20]]
    trace = {
        "version": 1,
        "rows": [
            {
                "index": 0,
                "source": "ignored",
                "corrupt": {"gaps": high_scores, "outputs": {"ignored": "text"}},
                "clean": {"gaps": high_scores[:1]},
            }
        ],
    }
    raw = json.dumps(trace).encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()
    monkeypatch.setattr(runner, "RANKED_TRACE_SHA256", digest)
    monkeypatch.setattr(runner, "MATCHED_BUDGETS", {"corrupt": 2, "clean": 1})
    input_path = tmp_path / "ranked.json"
    input_path.write_bytes(raw)
    output = tmp_path / "selection.json"

    summary = runner.run(input_path, output)
    encoded = output.read_bytes()
    assert summary == {
        "matched_feasible": {"corrupt": True, "clean": False},
        "selection_sha256": hashlib.sha256(encoded).hexdigest(),
    }
    artifact = json.loads(encoded)
    assert artifact["ranked_trace_sha256"] == digest
    assert artifact["sides"]["clean"]["line"] == {"matched": [], "natural": []}
    assert b"ignored" not in encoded
    with pytest.raises(FileExistsError):
        runner.run(input_path, output)
    assert output.read_bytes() == encoded
    input_path.write_bytes(raw + b"\n")
    with pytest.raises(ValueError, match="SHA-256 differs"):
        runner.run(input_path, tmp_path / "unauthorized.json")
    assert not (tmp_path / "unauthorized.json").exists()
