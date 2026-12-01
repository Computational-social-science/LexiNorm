"""Exercise the blind-review CLI with planted review records."""

import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "validation" / "lexinorm_review.py"
FIELDS = (
    "case_id",
    "original_window",
    "original_source",
    "review_decision",
    "proposed_window",
    "reason_or_uncertainty",
)


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


@pytest.fixture
def evidence(tmp_path):
    witness = {
        "approved_cases": 0,
        "manifests_not_sealed": True,
        "blocks": 2,
        "cases": [],
    }
    rows = []
    for label, before, after in (
        ("keep", "Café", "Café"),
        ("split", "twowords", "two words"),
        ("merge", "class ifier", "classifier"),
    ):
        case_id = f"SECRET-{label}"
        source = f"locator-{label}"
        witness["cases"].append(
            {
                "id": case_id,
                "provenance_start": source,
                "block": "merge-only" if label == "merge" else "paired",
                "screening_stratum": label,
                "input_sha256": sha(before),
                "target_sha256": sha(after),
                "family_sha256": sha(case_id),
            }
        )
        rows.append(
            [case_id, before, source, label, after if label != "keep" else "", ""]
        )
    path = tmp_path / "witness.json"
    path.write_text(json.dumps(witness), encoding="utf-8")
    return path, rows


def review(tmp_path, witness, rows_a, rows_b, receipt=None, adjudication=None):
    sheets = []
    for name, rows in (("a", rows_a), ("b", rows_b)):
        sheet = tmp_path / f"{name}.csv"
        with sheet.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(FIELDS)
            writer.writerows(rows)
        sheets.append(sheet)
    args = ["--witness", witness, "--sheet-a", sheets[0], "--sheet-b", sheets[1]]
    if receipt:
        args += ["--private-receipt", receipt]
    if adjudication:
        path = tmp_path / "adjudication.json"
        path.write_text(json.dumps(adjudication), encoding="utf-8")
        args += ["--adjudication", path]
    result = subprocess.run(
        [sys.executable, SCRIPT, *args], capture_output=True, text=True, check=False
    )
    assert "SECRET-" not in result.stdout + result.stderr
    return result


def test_agreement_and_exact_context(tmp_path, evidence):
    witness, rows = evidence
    result = review(tmp_path, witness, rows, list(reversed(rows)))
    assert result.returncode == 2
    report = json.loads(result.stdout)
    assert (
        report["compatible_keep_split_blocks"] == report["compatible_merge_blocks"] == 1
    )
    assert report["status"] == "INDETERMINATE"
    assert report["human_independence_verified"] is False
    assert all(stratum["compatible"] == 1 for stratum in report["strata"].values())


def test_pending_dissent_and_receipt_bound_adjudication(tmp_path, evidence):
    witness, rows_a = evidence
    rows_b = [row.copy() for row in reversed(rows_a)]
    rows_b[0][3:] = ["", "", ""]
    rows_b[1][3:] = ["AMBIGUOUS", "", "There may be a compound."]
    receipt = tmp_path / "private.json"
    initial = review(tmp_path, witness, rows_a, rows_b, receipt)
    assert initial.returncode == 2
    summary = json.loads(initial.stdout)
    assert summary["strata"]["merge"]["pending"] == 1
    assert summary["strata"]["split"]["unresolved"] == 1
    assert summary["strata"]["split"]["disagreements"] == 1
    record = json.loads(receipt.read_bytes())
    dissent = record["cases"][1]
    assert dissent["review_a"]["decision"] == "SPLIT"
    assert dissent["review_b"]["decision"] == "AMBIGUOUS"
    assert dissent["agree"] is False
    adjudication = {
        "inputs": record["inputs"],
        "cases": [
            {
                "id": dissent["id"],
                "decision": "CONFIRM_WITNESS",
                "reason": "Original source and correction agree.",
            }
        ],
    }
    accepted = review(tmp_path, witness, rows_a, rows_b, adjudication=adjudication)
    assert accepted.returncode == 2
    assert json.loads(accepted.stdout)["compatible_keep_split_blocks"] == 1
    rows_b[1][-1] = "Modified after adjudication"
    stale = review(tmp_path, witness, rows_a, rows_b, adjudication=adjudication)
    assert stale.returncode == 1


@pytest.mark.parametrize(
    "defect",
    ["replay", "missing", "duplicate", "wrong_source", "wrong_text", "blank_edit"],
)
def test_reject_malformed_or_misaligned_returns(tmp_path, evidence, defect):
    witness, rows_a = evidence
    rows_b = [row.copy() for row in reversed(rows_a)]
    if defect == "replay":
        rows_b.reverse()
    elif defect == "missing":
        rows_b.pop()
    elif defect == "duplicate":
        rows_b[0] = rows_b[1].copy()
    elif defect == "wrong_source":
        rows_b[0][2] = "unregistered locator"
    elif defect == "wrong_text":
        rows_b[0][1] += " "
    elif defect == "blank_edit":
        rows_b[0][4] = ""
    result = review(tmp_path, witness, rows_a, rows_b)
    assert result.returncode == 1
    assert not result.stdout


def test_agreement_on_alternative_target_remains_unresolved(tmp_path, evidence):
    witness, rows = evidence
    rows[1][4] = "two  words"
    result = review(tmp_path, witness, rows, list(reversed(rows)))
    summary = json.loads(result.stdout)
    assert summary["strata"]["split"]["two_labels"] == 1
    assert summary["strata"]["split"]["disagreements"] == 0
    assert summary["strata"]["split"]["unresolved"] == 1
    assert summary["compatible_keep_split_blocks"] == 0


def test_registered_mechanical_quota_does_not_certify_human_review(tmp_path, evidence):
    witness, source_rows = evidence
    provisional = json.loads(witness.read_bytes())
    cases = []
    rows = []
    for index in range(24):
        for original_case, source_row in zip(provisional["cases"], source_rows):
            case = original_case.copy()
            row = source_row.copy()
            row[0] += str(index)
            row[1] += f" [{index}]"
            if row[4]:
                row[4] += f" [{index}]"
            case.update(
                id=row[0],
                block=f"{case['block']}-{index}",
                family_sha256=sha(row[0]),
                input_sha256=sha(row[1]),
                target_sha256=sha(row[4] or row[1]),
            )
            cases.append(case)
            rows.append(row)
    provisional.update(blocks=48, cases=cases)
    witness.write_text(json.dumps(provisional), encoding="utf-8")
    result = review(tmp_path, witness, rows, list(reversed(rows)))
    assert result.returncode == 0
    summary = json.loads(result.stdout)
    assert summary["status"] == "MECHANICAL_REVIEW_QUOTA_MET"
    assert summary["human_independence_verified"] is False
    assert (
        summary["compatible_keep_split_blocks"]
        == summary["compatible_merge_blocks"]
        == 24
    )
