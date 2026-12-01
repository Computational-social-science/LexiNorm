"""Audit a sealed, fixed-set comparison of KEEP, SPLIT and MERGE outcomes."""

import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict

VERSION = "lexinorm-paired-v1"
STRATA = ("keep", "split", "merge")
REGISTERED_COUNTS = dict.fromkeys(STRATA, 24)
HASH = re.compile(r"[0-9a-f]{64}")
EXIT_STATUS = {"PASS": 0, "FAIL": 1, "INDETERMINATE": 2}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def record(raw):
    value = json.loads(raw, object_pairs_hook=unique_keys)
    if not isinstance(value, dict) or not isinstance(value.get("cases"), list):
        raise ValueError("Expected a JSON object with a cases array")
    if any(not isinstance(row, dict) for row in value["cases"]):
        raise ValueError("Expected a JSON object for each case")
    return value


def label(row, field):
    value = row.get(field)
    if not isinstance(value, str) or not value or value.strip() != value:
        raise ValueError(f"Invalid case field: {field}")
    return value


def reference_cases(reference, registered):
    expected = reference.get("expected")
    if (
        reference.get("version") != VERSION
        or not isinstance(expected, dict)
        or set(expected) != set(STRATA)
        or any(type(count) is not int or count < 1 for count in expected.values())
        or expected["keep"] != expected["split"]
    ):
        raise ValueError("Invalid version or registered counts")
    if expected != registered:
        raise ValueError(
            f"Reference counts differ from registered quotas: {registered}"
        )

    cases = {}
    blocks = defaultdict(Counter)
    owners = {}
    inputs = set()
    for row in reference["cases"]:
        case_id = label(row, "id")
        if case_id in cases:
            raise ValueError(f"Duplicate reference case: {case_id}")
        group = label(row, "source_group")
        source_id = label(row, "source_id")
        family = label(row, "family_sha256")
        block = label(row, "block")
        stratum = label(row, "stratum")
        input_sha = label(row, "input_sha256")
        target_sha = label(row, "target_sha256")
        if any(
            HASH.fullmatch(value) is None for value in (family, input_sha, target_sha)
        ):
            raise ValueError(f"Invalid case hash: {case_id}")
        if stratum not in STRATA or (input_sha == target_sha) != (stratum == "keep"):
            raise ValueError(f"Inconsistent stratum and target: {case_id}")
        for field, value in (
            ("source_group", group.casefold()),
            ("source_id", source_id),
            ("family_sha256", family),
            ("window_sha256", input_sha),
            ("window_sha256", target_sha),
        ):
            if owners.setdefault((field, value), block) != block:
                raise ValueError(f"{field} spans independent blocks: {case_id}")
        if input_sha in inputs:
            raise ValueError(
                f"Repeated input_sha256 within an independent block: {case_id}"
            )
        inputs.add(input_sha)
        blocks[block][stratum] += 1
        cases[case_id] = stratum

    block_forms = ({"keep": 1, "split": 1}, {"merge": 1})
    if any(counts not in block_forms for counts in blocks.values()):
        raise ValueError("Each block must contain one KEEP and one SPLIT or one MERGE")
    return cases, dict(expected), len(blocks)


def aligned_rows(outcomes, reference_sha, cases):
    if outcomes.get("reference_sha256") != reference_sha:
        raise ValueError("Outcomes point to another reference seal")
    seen = set()
    for row in outcomes["cases"]:
        case_id = label(row, "id")
        if case_id in seen or case_id not in cases:
            raise ValueError(f"Duplicate or unregistered outcome: {case_id}")
        seen.add(case_id)
        yield case_id, row


def outcome_cases(outcomes, reference_sha, cases):
    observed = {}
    for case_id, row in aligned_rows(outcomes, reference_sha, cases):
        results = (row.get("baseline"), row.get("candidate"))
        if any(result is not None and type(result) is not bool for result in results):
            raise ValueError(f"Outcome is neither Boolean nor null: {case_id}")
        observed[case_id] = results
    return observed


def sealed_reference(raw, expected_sha):
    if expected_sha != digest(raw):
        raise ValueError("Reference bytes differ from the registered SHA-256")
    return record(raw)


def materialize(reference_raw, expected_sha, predictions_raw):
    """Compare exact UTF-8 model output hashes to sealed target hashes."""
    reference = sealed_reference(reference_raw, expected_sha)
    reference_cases(reference, REGISTERED_COUNTS)
    cases = {row["id"]: row for row in reference["cases"]}
    outcomes = []
    for case_id, row in aligned_rows(record(predictions_raw), expected_sha, cases):
        case = cases[case_id]
        if row.get("input_sha256") != case["input_sha256"]:
            raise ValueError(f"Input SHA-256 differs from the seal: {case_id}")
        outcome = {"id": case_id}
        for arm in ("baseline", "candidate"):
            prediction = row.get(arm)
            if prediction is not None and not isinstance(prediction, str):
                raise ValueError(
                    f"Prediction is neither text nor null: {case_id} {arm}"
                )
            outcome[arm] = (
                None
                if prediction is None
                else digest(prediction.encode("utf-8")) == case["target_sha256"]
            )
        outcomes.append(outcome)
    return {"reference_sha256": expected_sha, "cases": outcomes}


def measure(cases, expected, blocks, outcomes):
    strata = {
        stratum: {
            "expected": expected[stratum],
            "registered": 0,
            "complete": 0,
            "baseline_success": 0,
            "candidate_success": 0,
            "improved_ids": [],
            "regressed_ids": [],
            "missing_ids": [],
        }
        for stratum in STRATA
    }
    for case_id, stratum in cases.items():
        counts = strata[stratum]
        counts["registered"] += 1
        baseline, candidate = outcomes.get(case_id, (None, None))
        if baseline is None or candidate is None:
            counts["missing_ids"].append(case_id)
            continue
        counts["complete"] += 1
        counts["baseline_success"] += baseline
        counts["candidate_success"] += candidate
        if baseline != candidate:
            counts["improved_ids" if candidate else "regressed_ids"].append(case_id)

    gates = {}
    for stratum, counts in strata.items():
        covered = counts["expected"] == counts["registered"] == counts["complete"]
        informative = counts["baseline_success"] > 0
        regression = bool(counts["regressed_ids"])
        gates[f"{stratum}_no_regressions"] = (
            "FAIL" if regression else "PASS" if covered else "INDETERMINATE"
        )
        if stratum == "keep":
            opportunity = counts["baseline_success"] < counts["complete"]
            gates["keep_positive_prevention"] = (
                "PASS"
                if counts["improved_ids"]
                else "FAIL" if covered and opportunity else "INDETERMINATE"
            )
        else:
            gates[f"{stratum}_baseline_success"] = (
                "PASS" if informative else "INDETERMINATE"
            )
        gates[f"{stratum}_coverage"] = "PASS" if covered else "INDETERMINATE"
        counts["improved"] = len(counts["improved_ids"])
        counts["regressed"] = len(counts["regressed_ids"])
        counts["change_in_success_rate"] = (
            (counts["candidate_success"] - counts["baseline_success"])
            / counts["complete"]
            if covered and counts["complete"]
            else None
        )

    coverage = all(gates[f"{stratum}_coverage"] == "PASS" for stratum in STRATA)
    if not coverage:
        status = "INDETERMINATE"
    elif "FAIL" in gates.values():
        status = "FAIL"
    else:
        status = "INDETERMINATE" if "INDETERMINATE" in gates.values() else "PASS"
    return {"status": status, "blocks": blocks, "strata": strata, "gates": gates}


def score(reference_raw, expected_sha, outcomes_raw):
    """Calculate a verdict from matched, precomputed Boolean outcomes."""
    return _score(reference_raw, expected_sha, outcomes_raw, REGISTERED_COUNTS)


def _score(reference_raw, expected_sha, outcomes_raw, registered):
    try:
        cases, expected, blocks = reference_cases(
            sealed_reference(reference_raw, expected_sha), registered
        )
        outcomes = outcome_cases(record(outcomes_raw), expected_sha, cases)
    except (ValueError, UnicodeError, RecursionError) as error:
        return {"status": "INDETERMINATE", "reason": str(error)}
    result = measure(cases, expected, blocks, outcomes)
    return {"reference_sha256": expected_sha, **result}


def control_score(pairs, expected=2):
    cases = []
    outputs = []
    for stratum, outcomes in pairs.items():
        for index, (baseline, candidate) in enumerate(outcomes):
            case_id = f"{stratum}-{index}"
            block = f"{'merge' if stratum == 'merge' else 'matched'}-{index}"
            input_sha = digest(case_id.encode())
            target_sha = (
                input_sha if stratum == "keep" else digest(f"{case_id}-ok".encode())
            )
            cases.append(
                dict(
                    id=case_id,
                    stratum=stratum,
                    block=block,
                    source_id=case_id,
                    source_group=block,
                    family_sha256=input_sha,
                    input_sha256=input_sha,
                    target_sha256=target_sha,
                )
            )
            outputs.append(dict(id=case_id, baseline=baseline, candidate=candidate))
    reference = json.dumps(
        dict(version=VERSION, expected=dict.fromkeys(STRATA, expected), cases=cases)
    ).encode()
    sha = digest(reference)
    outcomes = json.dumps(dict(reference_sha256=sha, cases=outputs)).encode()
    return _score(reference, sha, outcomes, dict.fromkeys(STRATA, expected))


def controls():
    good = {
        "keep": [(False, True), (True, True)],
        "split": [(True, True), (False, False)],
        "merge": [(True, True), (False, False)],
    }
    scenarios = {
        "valid": (good, 2, "PASS"),
        "introduced_keep_edit": (
            {**good, "keep": [(False, True), (True, False)]},
            2,
            "FAIL",
        ),
        "lost_split": ({**good, "split": [(True, False), (False, True)]}, 2, "FAIL"),
        "lost_merge": ({**good, "merge": [(True, False), (False, True)]}, 2, "FAIL"),
        "always_abstain": (
            {
                **good,
                "split": [(True, False), (False, False)],
                "merge": [(True, False), (False, False)],
            },
            2,
            "FAIL",
        ),
        "no_keep_opportunity": (
            {**good, "keep": [(True, True), (True, True)]},
            2,
            "INDETERMINATE",
        ),
        "no_keep_improvement": (
            {**good, "keep": [(False, False), (True, True)]},
            2,
            "FAIL",
        ),
        "no_split_baseline_success": (
            {**good, "split": [(False, False), (False, True)]},
            2,
            "INDETERMINATE",
        ),
        "missing_outcome": (
            {**good, "split": [(True, None), (False, False)]},
            2,
            "INDETERMINATE",
        ),
        "shortfall": (good, 3, "INDETERMINATE"),
    }
    checked = {}
    for name, (pairs, expected, verdict) in scenarios.items():
        result = control_score(pairs, expected)
        if result["status"] != verdict or "gates" not in result:
            raise RuntimeError(f"Control {name} expected {verdict}, observed {result}")
        checked[name] = {"expected": verdict, "observed": result["status"]}
    return checked


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("controls")
    for name, input_flag in (("score", "--outcomes"), ("materialize", "--predictions")):
        command = commands.add_parser(name)
        command.add_argument("--reference", type=argparse.FileType("rb"), required=True)
        command.add_argument("--reference-sha256", required=True)
        command.add_argument(input_flag, type=argparse.FileType("rb"), required=True)
    options = parser.parse_args()
    if options.command == "controls":
        print(json.dumps(controls(), indent=2))
        return 0
    if options.command == "materialize":
        try:
            result = materialize(
                options.reference.read(),
                options.reference_sha256,
                options.predictions.read(),
            )
        except (ValueError, UnicodeError, RecursionError) as error:
            parser.exit(2, f"Invalid prediction evidence: {error}\n")
        print(json.dumps(result, indent=2))
        return 0
    result = score(
        options.reference.read(), options.reference_sha256, options.outcomes.read()
    )
    print(json.dumps(result, indent=2))
    return EXIT_STATUS[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
