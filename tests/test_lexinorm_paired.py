"""Test the sealed evaluator through its public command-line inputs."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "validation" / "lexinorm_paired.py"


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@pytest.fixture
def evidence():
    cases = []
    predictions = []
    examples = (
        ("keep", "naïve\r\n", "naïve\r\n", "naïve\n"),
        ("split", "twowords", "two words", "two words"),
        ("merge", "over lap", "overlap", "overlap"),
    )
    for index in range(24):
        for stratum, original, target, baseline in examples:
            label = "merge" if stratum == "merge" else "pair"
            block = f"{label}-source-{index}"
            case_id = f"{stratum}-{index}"
            suffix = f" [{index}]"
            cases.append(
                {
                    "id": case_id,
                    "stratum": stratum,
                    "block": block,
                    "source_id": f"file#L{len(cases)}",
                    "source_group": block,
                    "family_sha256": sha(case_id),
                    "input_sha256": sha(original + suffix),
                    "target_sha256": sha(target + suffix),
                }
            )
            predictions.append(
                {
                    "id": case_id,
                    "input_sha256": sha(original + suffix),
                    "baseline": baseline + suffix,
                    "candidate": target + suffix,
                }
            )
    manifest = {
        "version": "lexinorm-paired-v1",
        "expected": dict.fromkeys(("keep", "split", "merge"), 24),
        "cases": cases,
    }
    return manifest, predictions


def run(tmp, reference, rows, command, pin=None, rows_pin=None):
    manifest = tmp / "reference.json"
    raw = json.dumps(reference)
    manifest.write_bytes(raw.encode("utf-8"))
    source = tmp / f"{command}.json"
    source.write_text(
        json.dumps({"reference_sha256": rows_pin or sha(raw), "cases": rows}),
        encoding="utf-8",
    )
    return subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            command,
            "--reference",
            str(manifest),
            "--reference-sha256",
            pin or sha(raw),
            "--predictions" if command == "materialize" else "--outcomes",
            str(source),
        ],
        capture_output=True,
        check=False,
        text=True,
    )


@pytest.mark.parametrize(
    ("candidate", "exit_code"), [("overlap", 0), ("over lap", 1), (None, 2)]
)
def test_materialize_then_score_exact_bytes(tmp_path, evidence, candidate, exit_code):
    reference, predictions = evidence
    predictions[-1]["candidate"] = None if candidate is None else candidate + " [23]"
    converted = run(tmp_path, reference, predictions, "materialize")
    assert converted.returncode == 0, converted.stderr
    outcomes = json.loads(converted.stdout)["cases"]
    assert [*outcomes[:2], outcomes[-1]] == [
        dict(id="keep-0", baseline=False, candidate=True),
        dict(id="split-0", baseline=True, candidate=True),
        dict(
            id="merge-23",
            baseline=True,
            candidate=None if candidate is None else exit_code == 0,
        ),
    ]
    verdict = run(tmp_path, reference, outcomes, "score")
    assert verdict.returncode == exit_code
    counts = json.loads(verdict.stdout)["strata"]
    for count in counts.values():
        assert count["candidate_success"] - count["baseline_success"] == (
            count["improved"] - count["regressed"]
        )
    assert counts["keep"]["change_in_success_rate"] == 1.0
    assert counts["split"]["change_in_success_rate"] == 0.0
    if candidate is None:
        assert counts["merge"]["change_in_success_rate"] is None
    else:
        assert counts["merge"]["change_in_success_rate"] == (
            0.0 if exit_code == 0 else -1 / 24
        )


@pytest.mark.parametrize(
    "violation", ["input-pin", "reference-pin", "outcome-pin", "foreign", "duplicate"]
)
def test_materialize_rejects_misalignment(tmp_path, evidence, violation):
    reference, rows = evidence
    options = {}
    if violation == "input-pin":
        rows[0]["input_sha256"] = sha("wrong bytes")
    elif violation == "reference-pin":
        options["pin"] = sha("wrong bytes")
    elif violation == "outcome-pin":
        options["rows_pin"] = sha("wrong bytes")
    elif violation == "foreign":
        rows[0]["id"] = "foreign"
    else:
        rows.append(rows[0].copy())
    result = run(tmp_path, reference, rows, "materialize", **options)
    assert result.returncode == 2
    assert not result.stdout
    assert "Invalid prediction evidence" in result.stderr


@pytest.mark.parametrize("key", ["source_group", "source_id", "family_sha256"])
def test_shared_provenance_cannot_cross_blocks(tmp_path, evidence, key):
    reference, _ = evidence
    reference["cases"][-1][key] = reference["cases"][0][key]
    result = run(tmp_path, reference, [], "score")
    assert result.returncode == 2
    assert key in json.loads(result.stdout)["reason"]


def test_missing_keep_partner_cannot_be_accepted(tmp_path, evidence):
    reference, _ = evidence
    reference["cases"].pop(0)
    result = run(tmp_path, reference, [], "score")
    assert result.returncode == 2
    assert "block" in json.loads(result.stdout)["reason"]


def test_reused_exact_target_cannot_cross_blocks(tmp_path, evidence):
    reference, _ = evidence
    reference["cases"][-1]["target_sha256"] = reference["cases"][0]["input_sha256"]
    scored = run(tmp_path, reference, [], "score")
    assert scored.returncode == 2
    assert "window_sha256" in json.loads(scored.stdout)["reason"]


def test_paired_strata_cannot_assign_two_targets_to_one_input(tmp_path, evidence):
    reference, predictions = evidence
    keep, split = reference["cases"][:2]
    split["input_sha256"] = predictions[1]["input_sha256"] = keep["input_sha256"]
    converted = run(tmp_path, reference, predictions, "materialize")
    assert converted.returncode == 2
    assert not converted.stdout
    assert "Repeated input_sha256" in converted.stderr

    claimed = [
        dict(id=row["id"], baseline=row is not predictions[0], candidate=True)
        for row in predictions
    ]
    scored = run(tmp_path, reference, claimed, "score")
    assert scored.returncode == 2
    assert json.loads(scored.stdout)["status"] == "INDETERMINATE"
    assert "Repeated input_sha256" in json.loads(scored.stdout)["reason"]


def test_attested_keep_window_may_be_split_target_in_its_block(tmp_path, evidence):
    reference, predictions = evidence
    reference["cases"][1]["target_sha256"] = reference["cases"][0]["input_sha256"]
    predictions[1]["baseline"] = predictions[1]["candidate"] = predictions[0][
        "candidate"
    ]
    converted = run(tmp_path, reference, predictions, "materialize")
    assert converted.returncode == 0, converted.stderr
    scored = run(tmp_path, reference, json.loads(converted.stdout)["cases"], "score")
    assert scored.returncode == 0, scored.stdout


def test_self_sealed_smaller_declared_quota_cannot_pass(tmp_path, evidence):
    reference, predictions = evidence
    reference["expected"] = dict.fromkeys(reference["expected"], 1)
    reference["cases"] = reference["cases"][:3]
    converted = run(tmp_path, reference, predictions[:3], "materialize")
    assert converted.returncode == 2
    assert "registered quotas" in converted.stderr
    claimed = [
        dict(id=row["id"], baseline=True, candidate=True) for row in predictions[:3]
    ]
    scored = run(tmp_path, reference, claimed, "score")
    assert scored.returncode == 2
    assert "registered quotas" in json.loads(scored.stdout)["reason"]
