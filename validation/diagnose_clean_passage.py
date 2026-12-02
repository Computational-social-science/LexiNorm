"""Locate losses between candidate generation and exact passage repair."""

import argparse
import json
from collections import Counter
from pathlib import Path

from clean_passage_challenge import assess, digest, unique_index, write_json
from lexinorm_clean_work_probe import frozen_resources, read_input
from lexinorm_rfc_gap_selection import evidence_tier, file_sha256, flank_evidence

DIRECTIONS = ("split", "merge")
STAGES = (
    "ineligible",
    "weak",
    "strong_demoted",
    "strong_neutral",
    "promoted_collateral",
    "exact",
)
TIER_NAMES = {-1: "strong_demoted", 0: "strong_neutral"}


def score_candidates(text, model, protected, context):
    states = {}
    for gap in model.rank(text, protected(text)):
        tier = None
        if gap.high_confidence:
            _, closed, opened = flank_evidence(text, gap, context)
            tier = evidence_tier(gap.present, closed, opened)
        states[gap.offset, gap.present] = tier
    return states


def stage(states, target, exact):
    if target not in states:
        return "ineligible"
    tier = states[target]
    if tier is None:
        return "weak"
    if tier in TIER_NAMES:
        return TIER_NAMES[tier]
    if tier != 1:
        raise ValueError("Unknown evidence tier")
    return "exact" if exact else "promoted_collateral"


def aggregate(counts, sample):
    observed = sum(counts.values())
    if set(counts) - set(STAGES) or not 0 <= observed <= sample:
        raise ValueError("Invalid stage totals")
    enters = {key: counts[key] for key in STAGES}
    eligible = observed - enters["ineligible"]
    strong = eligible - enters["weak"]
    promoted = enters["exact"] + enters["promoted_collateral"]
    if strong != promoted + enters["strong_demoted"] + enters["strong_neutral"]:
        raise ValueError("Strong candidate stages do not partition")
    return {
        "observed": observed,
        "missing": sample - observed,
        "eligible": eligible,
        "strong": strong,
        "promoted": promoted,
        "exact": enters["exact"],
        "terminal_stages": enters,
    }


def diagnose(directory, results, model, protected, context):
    paths = {
        name: directory / name
        for name in ("input.jsonl", "keys.json", "prediction.json")
    }
    hashes = {name: file_sha256(path) for name, path in paths.items()}
    observed = dict(read_input(paths["input.jsonl"], hashes["input.jsonl"]))
    # Freeze reference-blind candidate states before opening the evaluator's keys.
    states = {
        key: score_candidates(text, model, protected, context)
        for key, text in observed.items()
    }
    keys = unique_index(json.loads(paths["keys.json"].read_bytes()))
    prediction = json.loads(paths["prediction.json"].read_bytes())
    records = unique_index(prediction["rows"])
    if not keys.keys() == observed.keys() == records.keys():
        raise ValueError("Blind inputs, references and predictions differ")
    if (
        prediction["input_sha256"] != hashes["input.jsonl"]
        or results["input_sha256"] != hashes["input.jsonl"]
        or results["private_predictions_sha256"] != hashes["prediction.json"]
    ):
        raise ValueError("Blind result digests differ")
    for key, candidates in states.items():
        promoted = sorted(
            position for position, tier in candidates.items() if tier == 1
        )
        if promoted != [tuple(edit) for edit in records[key]["edits"]]:
            raise ValueError("Blind prediction differs from candidate evidence")
    clean = {
        key["work"]: observed[row] for row, key in keys.items() if key["arm"] == "clean"
    }
    totals = {arm: Counter() for arm in DIRECTIONS}
    seen = set()
    for row, key in keys.items():
        arm = key["arm"]
        if arm == "clean":
            continue
        identity = (key["work"], arm)
        if identity in seen or arm not in totals:
            raise ValueError("Repeated or unknown evaluation case")
        seen.add(identity)
        score = assess(
            observed[row], clean[key["work"]], arm, key["target"], records[row]["edits"]
        )
        target = (key["target"], arm == "merge")
        outcome = stage(states[row], target, score["exact"])
        if score["target_selected"] != (outcome in {"exact", "promoted_collateral"}):
            raise ValueError("Target tier and scored selection disagree")
        totals[arm][outcome] += 1
    diagnostics = {
        arm: aggregate(counts, results["sample"]) for arm, counts in totals.items()
    }
    for arm, diag in diagnostics.items():
        group = results["groups"][arm]
        if (
            diag["observed"] != group["works"]
            or diag["exact"] != group["exact"]
            or diag["promoted"] != group["target_selected"]
            or diag["terminal_stages"]["promoted_collateral"]
            != group["target_with_collateral"]
        ):
            raise ValueError("Diagnostic differs from preregistered outcomes")
    return {
        "sample": results["sample"],
        "private_input_sha256": hashes,
        "directions": diagnostics,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("directory", "results", "corpus", "data-dir", "rfc-index", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    model, protected, context, index_digest = frozen_resources(args)
    result_bytes = args.results.read_bytes()
    report = diagnose(
        args.directory, json.loads(result_bytes), model, protected, context
    )
    if file_sha256(args.rfc_index) != index_digest:
        raise ValueError("Frozen index changed during replay")
    report.update(
        version=1,
        scope="Secondary diagnostic for planted spacing errors in selected passages",
        study_results_sha256_lf=digest(result_bytes.replace(b"\r\n", b"\n")),
        rfc_index_sha256=index_digest,
    )
    write_json(args.output, report)


if __name__ == "__main__":
    main()
