"""Recount the exact matched-budget OCR distance distribution."""

import argparse
import json
from collections import Counter
from functools import lru_cache
from math import comb
from pathlib import Path
from zlib import crc32

from verify_icdar_context_guard import READABLE_SHA
from verify_icdar_readable_distance import (
    DIRECTIONS,
    LISTING_SHA,
    WITNESS_SHA,
    coordinate_map,
    digest,
    distance,
    insist,
    parse,
    read_json,
    readable_runs,
    transform,
)

HERE = Path(__file__).resolve().parent


def file_costs(raw, proposals):
    """Measure all local choices using the independent banded edit-distance routine."""
    insist(len(proposals) <= 12, "File exceeds subset resource bound")
    ocr, observed, gold = parse(raw)
    runs, positions = readable_runs(observed, gold)
    coordinates = coordinate_map(ocr, observed, gold, positions)
    localized = []
    seen = set()
    for offset, present in proposals:
        gap = offset, present
        insist(
            type(offset) is int
            and type(present) is bool
            and offset not in seen
            and gap in coordinates,
            "Invalid frozen proposal",
        )
        location, _ = coordinates[gap]
        insist(location is not None, "Missing readable projection")
        localized.append((*location, present))
        seen.add(offset)

    @lru_cache(maxsize=None)
    def cost(index, edited):
        return distance(edited, runs[index][1])

    base = [cost(index, source) for index, (source, _) in enumerate(runs)]
    atoms = [
        (
            present,
            cost(index, transform(runs[index][0], [(offset, present)])) - base[index],
        )
        for index, offset, present in localized
    ]
    options = Counter()
    nonadditive = 0
    full = None
    for bitmask in range(1 << len(proposals)):
        by_run = {}
        deletions = 0
        isolated_delta = 0
        for bit, (index, offset, present) in enumerate(localized):
            if (bitmask >> bit) & 1:
                deletions += present
                isolated_delta += atoms[bit][1]
                by_run.setdefault(index, []).append((offset, present))
        delta = 0
        for index, toggles in by_run.items():
            delta += cost(index, transform(runs[index][0], toggles)) - base[index]
        options[bitmask.bit_count() - deletions, deletions, delta] += 1
        nonadditive += delta != isolated_delta
        full = sum(base) + delta
    return options, atoms, nonadditive, sum(base), full


def single_atom_coefficients(atoms, budget):
    """Expand one edit factor at a time after checking the additive prediction."""
    polynomial = Counter({(0, 0, 0): 1})
    wanted_insert, wanted_delete = budget
    for deletion, delta in atoms:
        next_terms = polynomial.copy()
        for (inserts, deletes, change), multiplicity in polynomial.items():
            changed_inserts = inserts + (not deletion)
            changed_deletes = deletes + deletion
            if changed_inserts <= wanted_insert and changed_deletes <= wanted_delete:
                next_terms[
                    changed_inserts, changed_deletes, change + delta
                ] += multiplicity
        polynomial = next_terms
    return Counter(
        {
            delta: count
            for (inserts, deletes, delta), count in polynomial.items()
            if (inserts, deletes) == budget
        }
    )


def member_coefficients(factors, budget):
    """Extract coefficients at the requested exponents using remaining budgets."""
    active = [row for row in factors if row != {(0, 0, 0): 1}]

    @lru_cache(maxsize=None)
    def coefficient(index, left_insert, left_delete):
        if left_insert < 0 or left_delete < 0:
            return Counter()
        if index == len(active):
            return (
                Counter({0: 1}) if (left_insert, left_delete) == (0, 0) else Counter()
            )
        counts = Counter()
        for (inserts, deletes, delta), ways in active[index].items():
            tail = coefficient(index + 1, left_insert - inserts, left_delete - deletes)
            for tail_delta, tail_ways in tail.items():
                counts[delta + tail_delta] += ways * tail_ways
        return counts

    return coefficient(0, *budget)


def recover_distribution(costs, budget, selected_cost):
    factors, atoms, violations, bases, fulls = zip(*costs, strict=True)
    atoms = [atom for member in atoms for atom in member]
    pool = sum(not state for state, _ in atoms), sum(state for state, _ in atoms)
    copy_distance = sum(bases)
    full_distance = sum(fulls)
    if sum(violations) == 0:
        delta_counts = single_atom_coefficients(atoms, budget)
        method = "atom_factors"
    else:
        delta_counts = member_coefficients(factors, budget)
        method = "member_coefficients"
    absolute = {copy_distance + delta: count for delta, count in delta_counts.items()}
    expected_total = comb(pool[0], budget[0]) * comb(pool[1], budget[1])
    insist(
        expected_total > 0
        and sum(absolute.values()) == expected_total
        and absolute.get(selected_cost, 0) > 0,
        "Independent coefficient count or achieved cost differs",
    )
    return {
        "budget": dict(zip(DIRECTIONS, budget, strict=True)),
        "pool": dict(zip(DIRECTIONS, pool, strict=True)),
        "subset_count": expected_total,
        "all_budgets_subset_count": 1 << sum(pool),
        "copy_distance": copy_distance,
        "full_rfc_distance": full_distance,
        "guard_distance": selected_cost,
        "best_distance": min(absolute),
        "worst_distance": max(absolute),
        "beat_copy": sum(
            ways for value, ways in absolute.items() if value < copy_distance
        ),
        "better_than_guard": sum(
            ways for value, ways in absolute.items() if value < selected_cost
        ),
        "equal_to_guard": absolute[selected_cost],
        "worse_than_guard": sum(
            ways for value, ways in absolute.items() if value > selected_cost
        ),
        "distance_counts": [
            {"distance": value, "subsets": ways}
            for value, ways in sorted(absolute.items())
        ],
    }, method


def check_report(target, expected):
    insist(
        json.dumps(target, sort_keys=True) == json.dumps(expected, sort_keys=True),
        "Independent frontier report differs",
    )


def verify(args):
    listing, _ = read_json(args.listing, LISTING_SHA, normalize=False)
    witness, _ = read_json(args.witness, WITNESS_SHA, normalize=False)
    prior, _ = read_json(HERE / "lexinorm-icdar-readable-distance.json", READABLE_SHA)
    guard, guard_digest = read_json(args.guard)
    target, frontier_digest = read_json(args.frontier)
    paths = [record["path"] for record in listing]
    insist(
        len(paths) == 48
        and paths == sorted(set(paths))
        and all(
            [row["path"] for row in source["members"]] == paths
            for source in (prior, guard, witness)
        )
        and guard["bindings"]["readable_report_sha256_lf"] == READABLE_SHA
        and guard["bindings"]["private_witness_sha256"] == WITNESS_SHA,
        "Unexpected frame or guard evidence",
    )
    proposals = [row["choices"]["rfc"] for row in witness["members"]]
    insist(
        sum(map(len, proposals)) == 24 and max(map(len, proposals)) <= 12,
        "Frame exceeds resource bound",
    )
    costs = []
    for entry, trace, baseline, toggles in zip(
        listing, witness["members"], prior["members"], proposals, strict=True
    ):
        raw = (args.data_root / entry["path"]).read_bytes()
        insist(
            len(raw) == entry["bytes"]
            and f"{crc32(raw):08x}" == entry["crc32"]
            and digest(raw) == trace["member_sha256"],
            "Frozen member differs",
        )
        record = file_costs(raw, toggles)
        insist(
            record[3] == baseline["arms"]["copy"]["distance"]
            and record[4] == baseline["arms"]["rfc"]["distance"],
            "Frozen member endpoint differs",
        )
        costs.append(record)
    selected = guard["arms"]["guard"]
    budget = tuple(selected["issued"][direction] for direction in DIRECTIONS)
    insist(
        all(type(amount) is int and amount >= 0 for amount in budget),
        "Invalid direction budget",
    )
    result, method = recover_distribution(costs, budget, selected["distance"])
    local_count = sum(sum(entry[0].values()) for entry in costs)
    check_report(
        target,
        {
            "version": 1,
            "bindings": {
                "guard_sha256_lf": guard_digest,
                "readable_sha256_lf": READABLE_SHA,
                "listing_sha256": LISTING_SHA,
                "witness_sha256": WITNESS_SHA,
            },
            "local_subsets_measured": local_count,
            "members": len(costs),
            **result,
        },
    )
    return {
        "version": 1,
        "frontier_sha256_lf": frontier_digest,
        "guard_sha256_lf": guard_digest,
        "checked_members": len(costs),
        "checked_local_subsets": local_count,
        "nonadditive_local_subsets": sum(entry[2] for entry in costs),
        "distribution_method": method,
        "verified": True,
    }


def main():
    data = HERE.parent / ".local-data"
    parser = argparse.ArgumentParser(description=__doc__)
    for name, path in {
        "listing": data / "icdar-2019-intake/english-members.json",
        "data-root": data / "icdar-2019-intake",
        "witness": data / "ranked-gaps/icdar-endorsement-v1.json",
    }.items():
        parser.add_argument("--" + name, type=Path, default=path)
    for name in ("guard", "frontier", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    try:
        insist(not args.output.exists(), "Use a fresh attestation path")
        result = verify(args)
        with args.output.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(result, indent=2, sort_keys=True) + "\n")
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(2, f"Independent matched-budget verification failed: {error}\n")


if __name__ == "__main__":
    main()
