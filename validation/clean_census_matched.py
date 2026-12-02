"""Compare RFC endorsement with two native local controls at full-frame issuance."""

import argparse
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from clean_passage_census import FRAME_SHA, SAMPLE_SHA, checked_json, partition
from clean_passage_challenge import (
    ARMS,
    assess,
    digest,
    score_pins,
    unique_index,
    write_json,
)
from lexinorm_clean_work_probe import frozen_resources
from lexinorm_rfc_gap_selection import evidence_tier, file_sha256, flank_evidence

CONTROLS = ("local", "allocation")


@dataclass(frozen=True)
class Case:
    work: str
    text: str
    reference: str
    target: int | None
    replay: tuple[tuple[int, bool], ...]


def matched(pool, endorsed):
    """Use local order globally and within matched observable anomaly groups."""
    counts = Counter(row for row, _, _ in pool)
    rank = {(row, offset): present for row, offset, present in pool}
    if len(rank) != len(pool) or any(
        rank.get((row, offset)) is not present for row, offset, present in endorsed
    ):
        raise ValueError("Endorsement coordinates outside native local pool")
    if not endorsed:
        return None
    quotas = Counter(counts[row] == 1 for row, _, _ in endorsed)
    remaining = quotas.copy()
    allocated = []
    for pick in pool:
        if remaining[singleton := counts[pick[0]] == 1]:
            allocated.append(pick)
            remaining[singleton] -= 1
    if any(remaining.values()):
        raise ValueError("Could not fill matched allocation quotas")
    return {"local": pool[: len(endorsed)], "allocation": allocated}


def native_choices(cases, model, protected, context):
    expected = set()
    pool = []
    eligibility = 0
    for row, case in enumerate(cases):
        expected.update((row, offset, present) for offset, present in case.replay)
        if len(case.replay) != len(set(case.replay)):
            raise ValueError("Repeated private endorsement coordinate")
        gaps = model.rank(case.text, protected(case.text))
        eligibility += len(gaps)
        for gap in gaps:
            if gap.high_confidence:
                key = (row, gap.offset, gap.present)
                _, closed, opened = flank_evidence(case.text, gap, context)
                promoted = evidence_tier(gap.present, closed, opened) == 1
                pool.append((gap.rank_key(row), key, promoted))
    pool.sort()
    order = [key for _, key, _ in pool]
    actual = [key for _, key, promoted in pool if promoted]
    if set(actual) != expected or len(actual) != sum(
        len(case.replay) for case in cases
    ):
        raise ValueError("Replayed endorsement coordinates differ from blind outputs")
    return order, actual, eligibility


def measure(cases, kind, picks):
    changes = defaultdict(list)
    for row, offset, present in picks:
        changes[row].append((offset, present))
    totals = Counter()
    exact, repaired = set(), set()
    for row, case in enumerate(cases):
        counts = assess(case.text, case.reference, kind, case.target, changes[row])
        totals.update(counts)
        if counts["exact"]:
            exact.add(row)
            if kind != "clean":
                repaired.add(row)
    totals["gaps_restored"] = totals["target_selected"]
    totals["correct_gaps_damaged"] = totals["off_target_edits"]
    return dict(totals), exact, repaired


def comparison(cases, kind, pool, endorsed, eligibility):
    totals, exact, repaired = measure(cases, kind, endorsed)
    controls = matched(pool, endorsed)
    output = {
        "observed_works": len(cases),
        "eligible_ascii_gaps": eligibility,
        "high_confidence_candidates": len(pool),
        "edit_budget": len(endorsed),
        "endorsement": totals,
        "controls": None,
    }
    if controls is None:
        return output
    multiplicity = Counter(row for row, _, _ in pool)
    output["endorsement_singleton_edits"] = sum(
        multiplicity[row] == 1 for row, _, _ in endorsed
    )
    results = {}
    for name in CONTROLS:
        picks = controls[name]
        observed, control_exact, control_repaired = measure(cases, kind, picks)
        results[name] = {
            "totals": observed,
            "shared_coordinates_with_endorsement": len(
                set(picks).intersection(endorsed)
            ),
            "singleton_edits": sum(multiplicity[row] == 1 for row, _, _ in picks),
            "endorsement_only_exact": len(exact - control_exact),
            "control_only_exact": len(control_exact - exact),
            "endorsement_only_exact_repairs": len(repaired - control_repaired),
            "control_only_exact_repairs": len(control_repaired - repaired),
        }
    output["controls"] = results
    return output


def collect(pins, directory):
    scored = score_pins(pins, directory)
    groups, locators, witnesses = scored[:3]

    def load(name):
        return json.loads((directory / name).read_bytes())

    observations = unique_index(
        [
            json.loads(line)
            for line in (directory / "input.jsonl").read_bytes().splitlines()
        ]
    )
    predictions = unique_index(load("prediction.json")["rows"])
    keys = unique_index(load("keys.json"))
    rows = {kind: [] for kind in ARMS}
    for item in locators:
        if "missing" in item:
            continue
        work = item["work"]
        reference = observations[digest(f"v1/{work}/clean".encode())]["text"]
        for kind in ARMS:
            key = digest(f"v1/{work}/{kind}".encode())
            edits = tuple(tuple(action) for action in predictions[key]["edits"])
            rows[kind].append(
                Case(
                    work,
                    observations[key]["text"],
                    reference,
                    keys[key]["target"],
                    edits,
                )
            )
    return rows, groups, witnesses


def run(args):
    frame = checked_json(args.frame, FRAME_SHA)
    original, complement = partition(frame)
    report_raw = args.census.read_bytes().replace(b"\r\n", b"\n")
    baseline = json.loads(report_raw)
    if (baseline["frame_sha256_lf"], baseline["original_sample_result_sha256_lf"]) != (
        FRAME_SHA,
        SAMPLE_SHA,
    ):
        raise ValueError("Census report identities differ")
    model, protected, context, index_digest = frozen_resources(args)
    records = {kind: [] for kind in ARMS}
    for name, pins, directory in (
        ("original", original, args.sample_directory),
        ("complement", complement, args.complement_directory),
    ):
        part, groups, witnesses = collect(pins, directory)
        if groups != baseline["cohorts"][name]["groups"] or any(
            baseline["replay_digests"][name].get(key) != value
            for key, value in witnesses.items()
        ):
            raise ValueError("Census part outcomes or binding digests differ")
        for kind in ARMS:
            records[kind].extend(part[kind])
    conditions = {}
    for kind, cases in records.items():
        ordered = sorted(cases, key=lambda item: item.work)
        if len({item.work for item in ordered}) != len(ordered):
            raise ValueError("Repeated work across sample and complement")
        pool, endorsed, eligibility = native_choices(ordered, model, protected, context)
        result = comparison(ordered, kind, pool, endorsed, eligibility)
        primary = baseline["cohorts"]["all"]["groups"][kind]
        if primary["eligible_gaps"] != eligibility or any(
            primary[key] != result["endorsement"][key]
            for key in primary
            if key != "eligible_gaps"
        ):
            raise ValueError("Replayed endorsement totals differ from census")
        conditions[kind] = result
    if file_sha256(args.rfc_index) != index_digest:
        raise ValueError("RFC index changed during matched replay")
    return {
        "version": 1,
        "scope": "Secondary matched-budget comparisons in the fixed 99-work frame",
        "frame_sha256_lf": FRAME_SHA,
        "census_results_sha256_lf": digest(report_raw),
        "rfc_index_sha256": index_digest,
        "conditions": conditions,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (
        "frame",
        "sample-directory",
        "complement-directory",
        "census",
        "corpus",
        "data-dir",
        "rfc-index",
        "output",
    ):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.output.exists():
            raise ValueError("Use a new output path")
        write_json(args.output, run(args))
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(2, f"Matched census replay failed: {error}\n")


if __name__ == "__main__":
    main()
