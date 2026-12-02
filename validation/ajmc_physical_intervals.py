"""Recount checker outcomes after collapsing repeated printed intervals."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

if __package__:
    from .ajmc_entity_checker import evidence_key
else:
    from ajmc_entity_checker import evidence_key

LOCATOR = Path("validation/lexinorm-ajmc-span-location.json")
AUDIT = Path("validation/lexinorm-ajmc-span-verification.json")
LEDGER = Path(".local-data/ajmc-source/span-ledger-v1.json")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def read_json(path, normalized=False):
    raw = path.read_bytes()
    if normalized:
        raw = raw.replace(b"\r\n", b"\n")
    return json.loads(raw), raw


def recount(mentions, correct):
    occurrences = []
    for item in mentions:
        match = item["correct"]
        wrong = item["wrong"]
        if match["status"] != "unique" or wrong["status"] == "unique":
            continue
        candidate = match["candidates"][0]
        occurrences.append(
            {
                "page": item["page"],
                "line": candidate["line"],
                "start": candidate["start"],
                "end": candidate["end"],
                "type": item["type"],
                "observed": item["observed"],
                "manual": match["reading"],
                "predicted": correct(item["observed"]),
            }
        )

    intervals = defaultdict(list)
    for case in occurrences:
        intervals[(case["page"], case["line"], case["start"], case["end"])].append(case)

    counts = Counter()
    by_type = defaultdict(Counter)
    conflicts = 0
    for key, variants in intervals.items():
        counts["physical_intervals"] += 1
        if len(variants) > 1:
            counts["repeated_physical_intervals"] += 1
        triplets = {
            (row["observed"], row["manual"], row["predicted"]) for row in variants
        }
        if len(triplets) != 1:
            counts["conflicting_intervals"] += 1
            conflicts += 1
            continue
        observed, manual, predicted = next(iter(triplets))
        type_values = sorted({row["type"] for row in variants})
        counts["consistent_intervals"] += 1
        if observed == manual:
            outcome = "clean_preserved" if predicted == observed else "clean_damaged"
        elif predicted == manual:
            outcome = "different_repaired"
        elif predicted == observed:
            outcome = "different_unchanged"
        else:
            outcome = "different_changed_inexact"
        counts[outcome] += 1
        for entity_type in type_values:
            by_type[entity_type][outcome] += 1

    for key in (
        "physical_intervals",
        "repeated_physical_intervals",
        "conflicting_intervals",
        "consistent_intervals",
        "clean_preserved",
        "clean_damaged",
        "different_repaired",
        "different_unchanged",
        "different_changed_inexact",
    ):
        counts.setdefault(key, 0)
    return {
        "occurrences": len(occurrences),
        "counts": dict(sorted(counts.items())),
        "by_type": {
            kind: dict(sorted(values.items()))
            for kind, values in sorted(by_type.items())
        },
    }


def run(
    data_dir=Path(".local-data"),
    locator_path=LOCATOR,
    audit_path=AUDIT,
    ledger_path=LEDGER,
):
    locator, locator_raw = read_json(locator_path, normalized=True)
    audit, audit_raw = read_json(audit_path, normalized=True)
    ledger, ledger_raw = read_json(ledger_path)
    if (
        audit.get("verified") is not True
        or audit.get("report_sha256_lf") != digest(locator_raw)
        or audit.get("bindings") != locator.get("bindings")
        or ledger.get("bindings") != locator.get("bindings")
        or audit.get("checked_mentions") != len(ledger.get("mentions", ()))
        or locator.get("mention_digests")
        != [evidence_key(row) for row in ledger["mentions"]]
        or locator["total"]["correct"]["unique"] != 70
    ):
        raise ValueError("Frozen locator evidence or occurrence denominator differs")

    from lexinorm_software_context import validate_environment

    from spelling_checker import SpellingChecker

    _, engine_hashes = validate_environment(data_dir)
    checker = SpellingChecker(data_dir)
    outcomes = recount(ledger["mentions"], checker.correct_text)
    counts = outcomes["counts"]
    if outcomes["occurrences"] != 70:
        raise ValueError("Primary occurrence denominator differs")
    return {
        "version": 1,
        "scope": "post hoc physical-interval sensitivity on the seven training pages",
        "bindings": {
            "locator_sha256_lf": digest(locator_raw),
            "locator_verification_sha256_lf": digest(audit_raw),
            "ledger_sha256": digest(ledger_raw),
            "checker_engine_sha256": engine_hashes,
        },
        "primary_occurrences": 70,
        **outcomes,
        "sensitivity_gate": {
            "no_conflicts": counts.get("conflicting_intervals", 0) == 0,
            "clean_damage": counts.get("clean_damaged", 0),
            "different_repaired": counts.get("different_repaired", 0),
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--data-dir", type=Path, default=Path(".local-data"))
    parser.add_argument("--locator", type=Path, default=LOCATOR)
    parser.add_argument("--verification", type=Path, default=AUDIT)
    parser.add_argument("--private", type=Path, default=LEDGER)
    args = parser.parse_args()
    try:
        if args.output.exists():
            raise ValueError("Use a fresh output path")
        result = run(args.data_dir, args.locator, args.verification, args.private)
        args.output.write_text(
            json.dumps(result, sort_keys=True, indent=2) + "\n", encoding="utf-8"
        )
        print(json.dumps(result["counts"], sort_keys=True))
    except (KeyError, OSError, TypeError, ValueError) as exc:
        parser.exit(2, f"Physical interval sensitivity recount failed: {exc}\n")


if __name__ == "__main__":
    main()
