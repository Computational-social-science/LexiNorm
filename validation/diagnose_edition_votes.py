"""Count paragraph votes at prespecified decisions in the exposed edition replay."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from xml.parsers.expat import ExpatError

from lexinorm_clean_work_probe import frozen_resources
from verify_clean_passage import check, count, digest
from verify_edition_context import (
    CENSUS,
    LEFT,
    RIGHT,
    dataset,
    frequencies,
    frozen,
    letters,
    score,
    text_digest,
)

POLICIES = ("rfc", "combined", "shuffled")
CONTROLS = ("local", "allocation")


def vote_category(desired, rival):
    if desired == rival:
        return "tied_positive" if desired else "zero_both"
    side = "desired" if desired > rival else "rival"
    strength = "supported" if max(desired, rival) >= 2 else "weak"
    return f"{side}_{strength}"


def vote_pair(text, gap, counts, *, want_toggle):
    offset, present = gap
    left = LEFT.search(text[:offset]).group().lower()
    right = RIGHT.match(text[offset + present :]).group().lower()
    closed = counts[0][left + right]
    opened = counts[1][left, right]
    return (opened, closed) if present != want_toggle else (closed, opened)


def exact_works(records, cases, decisions):
    exact = defaultdict(set)
    for entry in decisions:
        work = entry["work"]
        _, observed, target, _ = cases[work]
        for policy, edits in entry["choices"].items():
            if count(observed, records[work][0], target, edits)["exact"]:
                exact[policy].add(work)
    return exact


def focal_groups(kind, records, cases, decisions, arms):
    exact = exact_works(records, cases, decisions)
    if kind == "clean":
        altered = [(set(cases) - exact[policy]) for policy in ("rfc", "combined")]
        pairs = arms["combined"]["paired_against"]["rfc"]["exact"]
        shared = altered[0] & altered[1]
        check(
            len(shared)
            == len(cases) - pairs["retained"] - pairs["gained"] - pairs["lost"],
            "Incorrect clean overlap",
        )
        return {"altered_by_both": shared}

    available = set().union(*(exact[policy] for policy in CONTROLS)) - exact["rfc"]
    missed = available - exact["combined"]
    added = exact["combined"] - exact["rfc"]
    prior = arms["combined"]["previous_control_only_repairs_recovered"]["union"]
    paired = arms["combined"]["paired_against"]["rfc"]["repairs"]
    check(
        len(available) == prior["available"]
        and len(available & added) == prior["recovered"]
        and len(added) == paired["gained"]
        and len(exact["rfc"] - exact["combined"]) == paired["lost"],
        "Noisy diagnostic case sets differ from sealed repair counts",
    )
    return {"missed_control_only_repairs": missed, "added_combined_repairs": added}


def summarize(works, kind, records, cases, decisions, model, protected):
    histogram = {name: Counter() for name in ("same_work", "shuffled")}
    categories = {name: Counter() for name in histogram}
    edit_status = {policy: Counter() for policy in POLICIES}
    focal = 0
    eligible = 0
    for work in sorted(works):
        _, text, target, _ = cases[work]
        entry = decisions[work]
        donor = entry["shuffled_work"]
        original, own, _ = records[work]
        other = {
            key: paragraph
            for key, paragraph in records[donor][1].items()
            if letters(original) not in letters(paragraph)
        }
        check(
            entry["context_sha256"] == text_digest(own)
            and entry["shuffled_context_sha256"] == text_digest(other),
            "Context differs from the sealed decision",
        )
        counts = {
            "same_work": frequencies(own),
            "shuffled": frequencies(other),
        }
        edits = {
            policy: set(map(tuple, entry["choices"][policy])) for policy in POLICIES
        }
        high = {
            (gap.offset, gap.present)
            for gap in model.rank(text, protected(text))
            if gap.high_confidence
        }
        check(
            set.union(*edits.values()) <= high,
            "Sealed edit lies outside candidate pool",
        )
        toggles = (
            sorted(edits["rfc"] | edits["combined"])
            if kind == "clean"
            else [(target, kind == "merge")]
        )
        for gap in toggles:
            focal += 1
            eligible += gap in high
            for context, evidence in counts.items():
                desired, rival = vote_pair(
                    text, gap, evidence, want_toggle=kind != "clean"
                )
                histogram[context][desired, rival] += 1
                categories[context][vote_category(desired, rival)] += 1
            for policy, selections in edits.items():
                selected = gap in selections
                collateral = len(selections) - selected
                edit_status[policy].update(
                    focal_edit_selected=int(selected),
                    other_edits=collateral,
                    focal_with_other_edits=int(selected and collateral > 0),
                    focal_left_unchanged=int(not selected),
                )
    return {
        "inputs": len(works),
        "focal_positions": focal,
        "focal_positions_in_high_confidence_pool": eligible,
        "policy_actions": edit_status,
        "paragraph_votes": {
            context: {
                "categories": categories[context],
                "histogram": [
                    {"desired": desired, "rival": rival, "positions": positions}
                    for (desired, rival), positions in sorted(pairs.items())
                ],
            }
            for context, pairs in histogram.items()
        },
    }


def run(args):
    census = frozen(args.census, CENSUS)
    public_raw = args.report.read_bytes().replace(b"\r\n", b"\n")
    public = json.loads(public_raw)
    witness_raw = args.private_witness.read_bytes()
    witness = json.loads(witness_raw)
    verification_raw = args.verification.read_bytes().replace(b"\r\n", b"\n")
    verification = json.loads(verification_raw)
    check(
        public["version"] == witness["version"] == verification["version"] == 1
        and public["bindings"] == witness["bindings"]
        and public["bindings"]["census_sha256_lf"] == CENSUS
        and public["bindings"]["context_manifest_sha256"]
        == verification["context_manifest_sha256"]
        and public["private_witness_sha256"]
        == verification["private_witness_sha256"]
        == digest(witness_raw)
        and verification["report_sha256_lf"] == digest(public_raw)
        and verification["development_gate"] == public["development_gate"],
        "Attested edition replay differs",
    )
    records, rows = dataset(
        args.sample_directory, args.complement_directory, args.cache, census
    )
    work_order = sorted(records)
    donors = dict(zip(work_order, work_order[1:] + work_order[:1], strict=True))
    context_manifest = digest(
        json.dumps(
            {work: record[2] for work, record in records.items()},
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    )
    check(
        len(records) == verification["verified_works"]
        and len(rows) * len(records) == verification["verified_outcomes"]
        and rows.keys() == witness["conditions"].keys() == public["conditions"].keys()
        and context_manifest == verification["context_manifest_sha256"],
        "Reconstructed edition replay scope differs",
    )
    model, protected, _, index_sha = frozen_resources(args)
    check(index_sha == public["bindings"]["rfc_index_sha256"], "RFC index changed")
    conditions = {}
    for kind, cases in rows.items():
        entries = witness["conditions"][kind]
        decisions = {entry["work"]: entry for entry in entries}
        check(
            decisions.keys() == cases.keys() and len(entries) == len(cases),
            "Work roster differs",
        )
        for work, entry in decisions.items():
            row_id, text, _, baseline = cases[work]
            check(
                entry["id"] == row_id
                and entry["shuffled_work"] == donors[work]
                and entry["source_sha256"] == digest(text.encode())
                and list(map(tuple, entry["choices"]["rfc"])) == sorted(baseline),
                "Sealed work identity or original RFC coordinates differ",
            )
        arms = score(records, cases, entries, kind)
        check(
            arms == public["conditions"][kind]["arms"]
            and {policy: arm["totals"] for policy, arm in arms.items()}
            == verification["totals"][kind],
            "Rebuilt identities and aggregate outcome counts disagree",
        )
        groups = focal_groups(kind, records, cases, entries, arms)
        conditions[kind] = {
            name: summarize(works, kind, records, cases, decisions, model, protected)
            for name, works in groups.items()
        }
    check(
        digest(args.rfc_index.read_bytes()) == index_sha,
        "RFC index changed during diagnostic",
    )
    return {
        "version": 1,
        "scope": "Prespecified decisions from the exposed publisher edition replay",
        "edition_report_sha256_lf": digest(public_raw),
        "edition_verification_sha256_lf": digest(verification_raw),
        "conditions": conditions,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    validation = Path(__file__).resolve().parent
    data = validation.parent / ".local-data"
    study = data / "clean-passage-v1"
    for name, path in {
        "census": validation / "lexinorm-clean-passage-census.json",
        "report": validation / "lexinorm-edition-context-results.json",
        "verification": validation / "lexinorm-edition-context-verification.json",
        "private-witness": study / "edition-context-witness-v1.json",
        "sample-directory": study / "run",
        "complement-directory": study / "complement",
        "cache": study / "cache",
        "corpus": data / "software-context/corpus.jsonl",
        "data-dir": data,
        "rfc-index": data / "rfc-context/context.sqlite3",
    }.items():
        parser.add_argument("--" + name, type=Path, default=path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.output.exists():
            raise ValueError("Use a fresh diagnostic output path")
        result = run(args)
        with args.output.open("x", encoding="utf-8", newline="\n") as output:
            json.dump(result, output, indent=2, sort_keys=True)
            output.write("\n")
    except (
        OSError,
        ExpatError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
    ) as error:
        parser.exit(2, f"Edition vote diagnostic failed: {error}\n")


if __name__ == "__main__":
    main()
