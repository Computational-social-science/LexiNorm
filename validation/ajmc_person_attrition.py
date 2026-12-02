"""Audit which AjMC person-name locations have a pooled correction cue."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

if __package__:
    from .ajmc_mapping_check import QID, check, mapping_index
    from .verify_ajmc_span_locator import STATUSES
else:
    from ajmc_mapping_check import QID, check, mapping_index
    from verify_ajmc_span_locator import STATUSES

PERSON_OCCURRENCES = 94
STRATA = (
    "no_observed_key",
    "no_single_source_qid",
    "no_unambiguous_pooled_target_qid",
    "different_qid",
    "unchanged_target",
    "changed_target",
)


def locate_cue(entry, lookup):
    observed = entry["observed"]
    alternatives = lookup.get(observed)
    if alternatives is None:
        return "no_observed_key", None
    source_ids = entry["nel_lit_ids"]
    if len(source_ids) != 1 or not QID.fullmatch(source_ids[0]):
        return "no_single_source_qid", None
    if len(alternatives) != 1:
        return "no_unambiguous_pooled_target_qid", None
    target, identifiers = next(iter(alternatives.items()))
    ids = set(identifiers)
    if len(ids) != 1 or not QID.fullmatch(next(iter(ids))):
        return "no_unambiguous_pooled_target_qid", None
    if source_ids[0] not in ids:
        return "different_qid", None
    if observed == target:
        return "unchanged_target", None
    return "changed_target", target


def agreement(location, mapped):
    if location["status"] != "unique":
        return "unavailable"
    return "agrees" if location["reading"] == mapped else "disagrees"


def measure(people, lookup):
    totals = dict.fromkeys(STRATA, 0)
    by_location = {
        side: {kind: dict.fromkeys(STATUSES, 0) for kind in STRATA}
        for side in ("correct", "wrong")
    }
    lead_location = {
        side: Counter(dict.fromkeys(("agrees", "disagrees", "unavailable"), 0))
        for side in by_location
    }
    leads = []
    for entry in people:
        kind, target = locate_cue(entry, lookup)
        totals[kind] += 1
        for side, counts in by_location.items():
            counts[kind][entry[side]["status"]] += 1
        if target is not None:
            record = {key: entry[key] for key in ("page", "document", "mention")}
            for side in by_location:
                relation = agreement(entry[side], target)
                lead_location[side][relation] += 1
                record[f"{side}_status"] = entry[side]["status"]
                record[f"{side}_reading_vs_mapping"] = relation
            leads.append(record)
    return {
        "totals": totals,
        "by_correct_status": by_location["correct"],
        "by_wrong_status": by_location["wrong"],
        "changed_lead_readings": lead_location,
        "changed_leads": leads,
    }


def audit(mapping, private, report, verification):
    checked = check(mapping, private, report, verification)
    ledger = json.loads(private)
    by_type = json.loads(report)["types"]["pers"]
    people = [entry for entry in ledger["mentions"] if entry["type"] == "pers"]
    if len(people) != PERSON_OCCURRENCES or by_type["mentions"] != len(people):
        raise ValueError("Frozen person-mention scope differs")
    result = measure(people, mapping_index(mapping))
    for side in ("correct", "wrong"):
        recounted = {
            status: sum(row[status] for row in result[f"by_{side}_status"].values())
            for status in STATUSES
        }
        if recounted != by_type[side]:
            raise ValueError(f"Frozen person locator counts differ for {side} pages")
    return {
        "version": 1,
        "bindings": {
            **checked["bindings"],
            "private_ledger_sha256": hashlib.sha256(private).hexdigest(),
        },
        "person_occurrences": len(people),
        **result,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("mapping", "private", "report", "verification", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.output.exists():
            raise ValueError("Use a fresh attrition report path")
        result = audit(
            args.mapping.read_bytes(),
            args.private.read_bytes(),
            args.report.read_bytes(),
            args.verification.read_bytes(),
        )
        with args.output.open("xb") as output:
            output.write((json.dumps(result, indent=2, sort_keys=True) + "\n").encode())
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(2, f"AjMC person attrition failed: {error}\n")


if __name__ == "__main__":
    main()
