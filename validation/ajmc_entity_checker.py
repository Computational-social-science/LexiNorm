"""Score a frozen spelling checker on source-qualified annotated entity spans."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from spelling_checker import SpellingChecker

OUTCOMES = (
    "exact_preserved",
    "exact_damaged",
    "different_repaired",
    "different_unchanged",
    "different_changed_inexact",
)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def evidence_key(entry):
    raw = json.dumps(entry, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return digest(raw.encode())


def score(mentions, correct):
    counts = Counter(dict.fromkeys(OUTCOMES, 0))
    pages = {}
    for case in mentions:
        if case["correct"]["status"] != "unique" or case["wrong"]["status"] == "unique":
            continue
        observed = case["observed"]
        prediction = correct(observed)
        reference = case["correct"]["reading"]
        if observed == reference:
            effect = "exact_preserved" if prediction == observed else "exact_damaged"
        elif prediction == reference:
            effect = "different_repaired"
        elif prediction == observed:
            effect = "different_unchanged"
        else:
            effect = "different_changed_inexact"
        counts[effect] += 1
        pages.setdefault(case["page"], Counter(dict.fromkeys(OUTCOMES, 0)))[effect] += 1
    clean = counts["exact_preserved"] + counts["exact_damaged"]
    noisy = sum(counts.values()) - clean
    status = "INDETERMINATE"
    if clean and noisy:
        status = (
            "PASS"
            if counts["different_repaired"] and not counts["exact_damaged"]
            else "FAIL"
        )
    return {
        "counts": dict(counts),
        "by_page": pages,
        "initially_exact": clean,
        "initially_different": noisy,
        "status": status,
    }


def run(args):
    # The historical validator also binds the installed native checker sources.
    from lexinorm_software_context import validate_environment

    report_raw = args.locator.read_bytes().replace(b"\r\n", b"\n")
    report = json.loads(report_raw)
    audit = json.loads(args.verification.read_bytes())
    private = json.loads(args.private.read_bytes())
    bindings = report["bindings"]
    if (
        audit["verified"] is not True
        or audit["report_sha256_lf"] != digest(report_raw)
        or audit["bindings"] != bindings
        or private["bindings"] != bindings
        or audit["checked_mentions"] != len(private["mentions"])
        or report["mention_digests"]
        != [evidence_key(row) for row in private["mentions"]]
    ):
        raise ValueError("Locator attestation or per-occurrence evidence differs")
    _, hashes = validate_environment(args.dictionaries)
    checker = SpellingChecker(args.dictionaries)
    result = score(private["mentions"], checker.correct_text)
    for name, total_key in (
        ("initially_exact", "provisional_equal"),
        ("initially_different", "provisional_changed"),
    ):
        if result[name] != report["total"][total_key]:
            raise ValueError("Qualified denominator differs from the source recount")
    return {
        "version": 1,
        "locator_sha256_lf": digest(report_raw),
        "locator_audit_sha256_lf": digest(
            args.verification.read_bytes().replace(b"\r\n", b"\n")
        ),
        "engine_sha256": hashes,
        **result,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("locator", "verification", "private", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--dictionaries", type=Path, default=Path(".local-data"))
    args = parser.parse_args()
    try:
        if args.output.exists():
            raise ValueError("Use a fresh output path")
        result = run(args)
        with args.output.open("xb") as target:
            target.write((json.dumps(result, sort_keys=True, indent=2) + "\n").encode())
    except (KeyError, OSError, TypeError, ValueError) as exc:
        parser.exit(2, f"Entity-span checker comparison failed: {exc}\n")


if __name__ == "__main__":
    main()
