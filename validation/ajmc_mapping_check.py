"""Check qualified AjMC training occurrences against HIPE's pooled mapping."""

import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

if __package__:
    from .ajmc_train_pages import git_blob
    from .verify_ajmc_span_locator import evidence_digest
else:
    from ajmc_train_pages import git_blob
    from verify_ajmc_span_locator import evidence_digest

MAPPING_BLOB = "9db3fa23b9c9077eba8e188f6823ecc8c2251f03"
MAPPING_BYTES = 8621
HEADER = (
    "entity_surface\tgold_transcript\tlevenshtein_norm\t"
    "entity_fine_type\twikidata_id\tfrequency"
)
QID = re.compile(r"Q[0-9]+")
QID_URI = re.compile(r"https?://www\.wikidata\.org/(?:entity|wiki)/(Q[0-9]+)")
CATEGORIES = (
    "no_observed_key",
    "observed_without_manual_target",
    "exact_pair_without_bound_qid",
    "exact_pair_qid_agrees",
    "exact_pair_qid_disagrees",
    "exact_pair_qid_unresolved",
)


def mapping_index(raw):
    """Keep exact surface strings and preserve all rows for each surface pair."""
    head, *lines = raw.decode("utf-8-sig").split("\n")
    if head.removesuffix("\r") != HEADER:
        raise ValueError("Unexpected mapping columns")
    if lines and not lines[-1]:
        lines.pop()
    index = defaultdict(lambda: defaultdict(list))
    for number, line in enumerate(lines, 2):
        fields = line.removesuffix("\r").split("\t")
        if len(fields) != 6 or not fields[0] or not fields[1]:
            raise ValueError(f"Invalid mapping row {number}")
        observed, reading, _, _, identifier, _ = fields
        if identifier and identifier != "_" and not QID.fullmatch(identifier):
            match = QID_URI.fullmatch(identifier)
            if match is None:
                raise ValueError(f"Unexpected mapping identity field in row {number}")
            identifier = match[1]
        index[observed][reading].append(identifier)
    return index


def classification(entry, index):
    targets = index.get(entry["observed"])
    if targets is None:
        return "no_observed_key"
    reading = entry["correct"]["reading"]
    rows = targets.get(reading)
    if rows is None:
        return "observed_without_manual_target"
    observed_ids = set(entry["nel_lit_ids"])
    table_ids = {value for value in rows if QID.fullmatch(value)}
    if not observed_ids or not table_ids:
        return "exact_pair_without_bound_qid"
    if len(observed_ids) == len(table_ids) == 1 and all(
        QID.fullmatch(value) for value in rows
    ):
        return (
            "exact_pair_qid_agrees"
            if observed_ids == table_ids
            else "exact_pair_qid_disagrees"
        )
    return "exact_pair_qid_unresolved"


def score(entries, lookup):
    groups = {
        label: Counter(dict.fromkeys(CATEGORIES, 0)) for label in ("equal", "changed")
    }
    for row in entries:
        if row["correct"]["status"] != "unique" or row["wrong"]["status"] == "unique":
            continue
        key = "equal" if row["observed"] == row["correct"]["reading"] else "changed"
        groups[key][classification(row, lookup)] += 1
    return groups


def decode_bound_json(raw):
    normalized = raw.replace(b"\r\n", b"\n")
    return json.loads(normalized), hashlib.sha256(normalized).hexdigest()


def check(mapping, private, public, attestation):
    if len(mapping) != MAPPING_BYTES or git_blob(mapping) != MAPPING_BLOB:
        raise ValueError("Immutable correction table blob differs")
    ledger = json.loads(private)
    report, report_sha = decode_bound_json(public)
    verified, verified_sha = decode_bound_json(attestation)
    entries = ledger["mentions"]
    if (
        ledger["version"] != 1
        or ledger["version"] != report["version"]
        or ledger["version"] != verified["version"]
        or ledger["bindings"] != report["bindings"]
        or verified["bindings"] != report["bindings"]
        or verified["verified"] is not True
        or verified["report_sha256_lf"] != report_sha
        or verified["status"] != report["gate"]["status"]
        or verified["checked_mentions"] != len(entries)
        or report["total"]["mentions"] != len(entries)
        or report["mention_digests"] != [evidence_digest(entry) for entry in entries]
    ):
        raise ValueError("Private occurrences or verification binding differs")
    lookup = mapping_index(mapping)
    totals = score(entries, lookup)
    if any(
        sum(counts.values()) != report["total"][f"provisional_{label}"]
        for label, counts in totals.items()
    ):
        raise ValueError("Qualified occurrence totals differ from verified report")
    return {
        "version": 1,
        "bindings": {
            "correction_table_git_blob": MAPPING_BLOB,
            "location_report_sha256_lf": report_sha,
            "location_verification_sha256_lf": verified_sha,
        },
        "lookup_rows": sum(
            len(rows) for targets in lookup.values() for rows in targets.values()
        ),
        "lookup_distinct_observed": len(lookup),
        "qualified_equal": sum(totals["equal"].values()),
        "qualified_changed": sum(totals["changed"].values()),
        "counts": totals,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("mapping", "private", "report", "verification", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.output.exists():
            raise ValueError("Use a fresh mapping audit path")
        summary = check(
            args.mapping.read_bytes(),
            args.private.read_bytes(),
            args.report.read_bytes(),
            args.verification.read_bytes(),
        )
        with args.output.open("xb") as report:
            report.write(
                (json.dumps(summary, indent=2, sort_keys=True) + "\n").encode()
            )
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(2, f"AjMC mapping check failed: {error}\n")


if __name__ == "__main__":
    main()
