"""Validate returned blind reviews against a private, unsealed intake witness."""

import argparse
import csv
import io
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

from lexinorm_paired import HASH, REGISTERED_COUNTS, STRATA, digest, unique_keys

SHEET_FIELDS = (
    "case_id",
    "original_window",
    "original_source",
    "review_decision",
    "proposed_window",
    "reason_or_uncertainty",
)
DECISIONS = {stratum.upper() for stratum in STRATA} | {"AMBIGUOUS", "EXCLUDE"}
EDIT_DECISIONS = {"SPLIT", "MERGE"}
DEFERRED_DECISIONS = {"AMBIGUOUS", "EXCLUDE"}
COUNTS = (
    "presented",
    "two_labels",
    "disagreements",
    "pending",
    "unresolved",
    "compatible",
    "excluded",
)
QUOTA_MET = "MECHANICAL_REVIEW_QUOTA_MET"


def parse_json(raw, kind):
    try:
        result = json.loads(raw, object_pairs_hook=unique_keys)
    except (ValueError, UnicodeError):
        raise ValueError(f"Malformed {kind} JSON") from None
    if not isinstance(result, dict) or not isinstance(result.get("cases"), list):
        raise ValueError(f"Expected a {kind} object with a cases array")
    return result


def nonempty(value):
    return isinstance(value, str) and bool(value.strip()) and value == value.strip()


def witness_cases(raw):
    witness = parse_json(raw, "witness")
    if (
        witness.get("manifests_not_sealed") is not True
        or witness.get("approved_cases") != 0
    ):
        raise ValueError("Expected an unsealed witness for a pending intake")
    cases = {}
    blocks = defaultdict(Counter)
    ownership = {}
    inputs = set()
    for number, row in enumerate(witness["cases"], 1):
        if not isinstance(row, dict) or not all(
            nonempty(row.get(field))
            for field in ("id", "block", "provenance_start", "screening_stratum")
        ):
            raise ValueError(f"Invalid witness record {number}")
        case_id = row["id"]
        block = row["block"]
        stratum = row["screening_stratum"]
        if case_id in cases or stratum not in STRATA:
            raise ValueError(
                f"Duplicate case or unknown stratum in witness record {number}"
            )
        for field, scope in (
            ("family_sha256", "family"),
            ("input_sha256", "window"),
            ("target_sha256", "window"),
        ):
            value = row.get(field)
            if not isinstance(value, str) or not HASH.fullmatch(value):
                raise ValueError(f"Invalid hash in witness record {number}")
            if ownership.setdefault((scope, value), block) != block:
                raise ValueError(f"Reused family or window in witness record {number}")
        same_window = row["input_sha256"] == row["target_sha256"]
        if same_window != (stratum == "keep"):
            raise ValueError(
                f"Inconsistent stratum and hashes in witness record {number}"
            )
        if row["input_sha256"] in inputs:
            raise ValueError(f"Repeated input hash in witness record {number}")
        inputs.add(row["input_sha256"])
        cases[case_id] = row
        blocks[block][stratum] += 1
    if witness.get("blocks") != len(blocks) or any(
        counts not in ({"keep": 1, "split": 1}, {"merge": 1})
        for counts in blocks.values()
    ):
        raise ValueError("Witness must declare complete provisional block forms")
    return cases


def judgment(decision, proposed, reason, original, location):
    label = decision.strip().upper()
    if not label and not proposed and not reason.strip():
        return None
    if label not in DECISIONS:
        raise ValueError(f"Invalid or missing decision in {location}")
    if label in EDIT_DECISIONS and (not proposed.strip() or proposed == original):
        raise ValueError(f"Missing or unchanged proposed window in {location}")
    if label == "KEEP" and proposed not in ("", original):
        raise ValueError(f"KEEP changes the presented window in {location}")
    if label in DEFERRED_DECISIONS and (not reason.strip() or proposed):
        raise ValueError(
            f"Uncertain or excluded judgment requires a reason only in {location}"
        )
    window = original if label == "KEEP" else proposed
    return {
        "decision": label,
        "window_sha256": digest(window.encode("utf-8")) if window else None,
        "reason": reason.strip(),
    }


def boundary_target_matches(original, stratum, target_hash):
    if stratum == "keep":
        return digest(original.encode("utf-8")) == target_hash
    if stratum == "split":
        edits = (
            original[:index] + " " + original[index:]
            for index in range(1, len(original))
            if original[index - 1].isalpha() and original[index].isalpha()
        )
    else:
        edits = (
            original[:index] + original[index + 1 :]
            for index in range(1, len(original) - 1)
            if original[index] == " "
            and original[index - 1].isalpha()
            and original[index + 1].isalpha()
        )
    return any(digest(edited.encode("utf-8")) == target_hash for edited in edits)


def sheet_judgments(raw, cases, name):
    stream = io.StringIO(raw.decode("utf-8-sig"), newline="")
    reader = csv.reader(stream, strict=True)
    if tuple(next(reader, ())) != SHEET_FIELDS:
        raise ValueError(f"Unexpected columns in review sheet {name}")
    judgments = {}
    for number, fields in enumerate(reader, 2):
        location = f"sheet {name} record {number}"
        if len(fields) != len(SHEET_FIELDS):
            raise ValueError(f"Unexpected number of columns in {location}")
        case_id, original, source, decision, proposed, reason = fields
        if case_id not in cases or case_id in judgments:
            raise ValueError(f"Unknown or duplicate case in {location}")
        row = cases[case_id]
        if (
            source != row["provenance_start"]
            or digest(original.encode("utf-8")) != row["input_sha256"]
        ):
            raise ValueError(
                f"Presented source or window differs from the witness in {location}"
            )
        if not boundary_target_matches(
            original, row["screening_stratum"], row["target_sha256"]
        ):
            raise ValueError(f"Witness target violates the boundary rule in {location}")
        # A different reviewer proposal remains evidence of unresolved judgment,
        # even if its edit would be ineligible as the witnessed correction.
        judgments[case_id] = judgment(decision, proposed, reason, original, location)
    if judgments.keys() != cases.keys():
        raise ValueError(f"Case rows are missing from review sheet {name}")
    return judgments


def compatibility(review, row):
    return (
        review["decision"] == row["screening_stratum"].upper()
        and review["window_sha256"] == row["target_sha256"]
    )


def read_adjudication(raw, bindings, cases):
    if raw is None:
        return {}
    data = parse_json(raw, "adjudication")
    if data.get("inputs") != bindings:
        raise ValueError("Adjudication does not bind these exact inputs")
    decisions = {}
    for number, resolution in enumerate(data["cases"], 1):
        if not isinstance(resolution, dict):
            raise ValueError(f"Invalid adjudication record {number}")
        case_id = resolution.get("id")
        if not isinstance(case_id, str) or case_id not in cases or case_id in decisions:
            raise ValueError(
                f"Unknown or duplicate adjudicated case in record {number}"
            )
        decision = resolution.get("decision")
        reason = resolution.get("reason")
        if decision not in ("CONFIRM_WITNESS", "EXCLUDE", "AMBIGUOUS") or not nonempty(
            reason
        ):
            raise ValueError(
                f"Adjudication needs a supported decision and reason in record {number}"
            )
        decisions[case_id] = {"decision": decision, "reason": reason}
    return decisions


def compare(left, right, row, resolution):
    if left is None or right is None:
        outcome, agreement = "pending", None
    else:
        agreement = (left["decision"], left["window_sha256"]) == (
            right["decision"],
            right["window_sha256"],
        )
        if agreement and compatibility(left, row):
            outcome = "compatible"
        elif agreement and left["decision"] == "EXCLUDE":
            outcome = "excluded"
        else:
            outcome = "unresolved"
    if resolution is not None:
        if outcome != "unresolved":
            raise ValueError("Adjudication requires two returned, unresolved judgments")
        outcome = {
            "CONFIRM_WITNESS": "compatible",
            "EXCLUDE": "excluded",
            "AMBIGUOUS": "unresolved",
        }[resolution["decision"]]
    return outcome, agreement


def inspect(witness_raw, sheet_a_raw, sheet_b_raw, adjudication_raw=None):
    cases = witness_cases(witness_raw)
    if sheet_a_raw == sheet_b_raw:
        raise ValueError("Both review sheets contain identical bytes")
    left = sheet_judgments(sheet_a_raw, cases, "A")
    right = sheet_judgments(sheet_b_raw, cases, "B")
    bindings = {
        "witness_sha256": digest(witness_raw),
        "sheet_a_sha256": digest(sheet_a_raw),
        "sheet_b_sha256": digest(sheet_b_raw),
    }
    resolutions = read_adjudication(adjudication_raw, bindings, cases)
    strata = {stratum: dict.fromkeys(COUNTS, 0) for stratum in STRATA}
    compatible_blocks = defaultdict(set)
    receipt = []
    for case_id, row in cases.items():
        resolution = resolutions.get(case_id)
        status, agreement = compare(left[case_id], right[case_id], row, resolution)
        stratum = row["screening_stratum"]
        count = strata[stratum]
        count["presented"] += 1
        count["two_labels"] += agreement is not None
        count["disagreements"] += agreement is False
        count[status] += 1
        if status == "compatible":
            compatible_blocks[row["block"]].add(stratum)
        receipt.append(
            {
                "id": case_id,
                "review_a": left[case_id],
                "review_b": right[case_id],
                "agree": agreement,
                "adjudication": resolution,
                "status": status,
            }
        )
    matched = sum(group == {"keep", "split"} for group in compatible_blocks.values())
    merges = sum(group == {"merge"} for group in compatible_blocks.values())
    quota_met = (
        matched == REGISTERED_COUNTS["keep"] and merges == REGISTERED_COUNTS["merge"]
    )
    summary = {
        "status": QUOTA_MET if quota_met else "INDETERMINATE",
        "strata": strata,
        "compatible_keep_split_blocks": matched,
        "compatible_merge_blocks": merges,
        "registered_counts": REGISTERED_COUNTS,
        "human_independence_verified": False,
    }
    return summary, {"inputs": bindings, "cases": receipt}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--witness", required=True, type=Path)
    parser.add_argument("--sheet-a", required=True, type=Path)
    parser.add_argument("--sheet-b", required=True, type=Path)
    parser.add_argument(
        "--adjudication", type=Path, help="Private JSON resolutions with input seals"
    )
    parser.add_argument(
        "--private-receipt", type=Path, help="Write a new private JSON review receipt"
    )
    args = parser.parse_args()
    try:
        summary, receipt = inspect(
            args.witness.read_bytes(),
            args.sheet_a.read_bytes(),
            args.sheet_b.read_bytes(),
            args.adjudication.read_bytes() if args.adjudication else None,
        )
        if args.private_receipt:
            with args.private_receipt.open("x", encoding="utf-8") as output:
                json.dump(receipt, output, indent=2)
                output.write("\n")
    except (OSError, csv.Error, UnicodeError):
        print("Could not read or write the review artifacts", file=sys.stderr)
        return 1
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps(summary, indent=2))
    return 0 if summary["status"] == QUOTA_MET else 2


if __name__ == "__main__":
    sys.exit(main())
