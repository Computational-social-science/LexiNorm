"""Exact readable-distance distribution over direction-matched subsets of RFC edits."""

import argparse
from collections import Counter
from itertools import combinations
from math import comb
from pathlib import Path

from icdar_readable_distance import distance
from lexinorm_clean_work_probe import write_json
from verify_icdar_readable_distance import (
    LISTING_SHA,
    WITNESS_SHA,
    coordinate_map,
    digest,
    insist,
    parse,
    read_json,
    readable_runs,
    transform,
)

HERE = Path(__file__).resolve().parent
READABLE_SHA = "bb52a4fac13c5572122183e0ae0ca481414651f91b20b95f57ee983671b6ab8e"


def member_costs(raw, edits):
    """Count distinct edit subsets, including subsets that yield the same distance."""
    insist(len(edits) <= 12, "Per-file subset budget exceeded")
    ocr, observed, gold = parse(raw)
    runs, columns = readable_runs(observed, gold)
    mapping = coordinate_map(ocr, observed, gold, columns)
    localized = []
    seen = set()
    for offset, present in edits:
        insist(
            type(offset) is int
            and type(present) is bool
            and offset not in seen
            and (offset, present) in mapping,
            "Duplicate or invalid proposal",
        )
        location, _ = mapping[offset, present]
        insist(location is not None, "Proposal outside the readable endpoint")
        localized.append((*location, present))
        seen.add(offset)
    states = Counter()
    original = [distance(text, reference) for text, reference in runs]
    for size in range(len(edits) + 1):
        for subset in combinations(localized, size):
            by_run = {}
            for run, index, present in subset:
                by_run.setdefault(run, []).append((index, present))
            cost = sum(original)
            for run, toggles in by_run.items():
                text, reference = runs[run]
                cost += distance(transform(text, toggles), reference) - original[run]
            deletes = sum(item[2] for item in subset)
            states[size - deletes, deletes, cost] += 1
    return states


def convolve(members):
    total = Counter({(0, 0, 0): 1})
    for local in members:
        updated = Counter()
        for (a, b, c), count in total.items():
            for (i, j, cost), ways in local.items():
                updated[a + i, b + j, c + cost] += count * ways
        total = updated
    return total


def distribution(states, budget, pool, copy_cost, full_cost, selected_cost):
    choices = Counter(
        {cost: n for (i, j, cost), n in states.items() if (i, j) == budget}
    )
    totals = Counter()
    for (i, j, _), count in states.items():
        totals[i, j] += count
    expected_budgets = {
        (i, j): comb(pool[0], i) * comb(pool[1], j)
        for i in range(pool[0] + 1)
        for j in range(pool[1] + 1)
    }
    expected = expected_budgets[budget]
    insist(
        sum(states.values()) == 2 ** sum(pool)
        and totals == expected_budgets
        and states[0, 0, copy_cost] == states[pool[0], pool[1], full_cost] == 1
        and sum(choices.values()) == expected
        and choices[selected_cost] > 0,
        "Subset count, endpoint or achieved cost differs",
    )
    return {
        "budget": dict(zip(("insert_space", "delete_space"), budget)),
        "pool": dict(zip(("insert_space", "delete_space"), pool)),
        "subset_count": expected,
        "all_budgets_subset_count": sum(states.values()),
        "copy_distance": copy_cost,
        "full_rfc_distance": full_cost,
        "guard_distance": selected_cost,
        "best_distance": min(choices),
        "worst_distance": max(choices),
        "beat_copy": sum(n for cost, n in choices.items() if cost < copy_cost),
        "better_than_guard": sum(
            n for cost, n in choices.items() if cost < selected_cost
        ),
        "equal_to_guard": choices[selected_cost],
        "worse_than_guard": sum(
            n for cost, n in choices.items() if cost > selected_cost
        ),
        "distance_counts": [
            {"distance": cost, "subsets": choices[cost]} for cost in sorted(choices)
        ],
    }


def run(args):
    listing, _ = read_json(args.listing, LISTING_SHA, normalize=False)
    witness, _ = read_json(args.witness, WITNESS_SHA, normalize=False)
    prior, _ = read_json(HERE / "lexinorm-icdar-readable-distance.json", READABLE_SHA)
    guard, guard_hash = read_json(args.guard)
    paths = [row["path"] for row in listing]
    insist(
        len(paths) == 48
        and paths == sorted(set(paths))
        and all(
            [row["path"] for row in source["members"]] == paths
            for source in (prior, guard, witness)
        )
        and guard["bindings"]["readable_report_sha256_lf"] == READABLE_SHA
        and guard["bindings"]["private_witness_sha256"] == WITNESS_SHA,
        "Frozen comparison scope differs",
    )
    edits = [m["choices"]["rfc"] for m in witness["members"]]
    insertions = sum(not p for file in edits for _, p in file)
    deletions = sum(p for file in edits for _, p in file)
    insist(
        insertions + deletions == 24 and max(map(len, edits)) <= 12,
        "Frame exceeds budget",
    )
    costs = []
    for record, traced, member_edits in zip(
        listing, witness["members"], edits, strict=True
    ):
        raw = (args.data_root / record["path"]).read_bytes()
        insist(digest(raw) == traced["member_sha256"], "Frozen file bytes differ")
        costs.append(member_costs(raw, member_edits))
    guard_arm = guard["arms"]["guard"]
    budget = tuple(guard_arm["issued"][key] for key in ("insert_space", "delete_space"))
    result = distribution(
        convolve(costs),
        budget,
        (insertions, deletions),
        prior["arms"]["copy"]["readable_distance"],
        prior["arms"]["rfc"]["readable_distance"],
        guard_arm["distance"],
    )
    return {
        "version": 1,
        "bindings": {
            "guard_sha256_lf": guard_hash,
            "readable_sha256_lf": READABLE_SHA,
            "listing_sha256": LISTING_SHA,
            "witness_sha256": WITNESS_SHA,
        },
        "local_subsets_measured": sum(sum(item.values()) for item in costs),
        "members": len(costs),
        **result,
    }


def main():
    data = HERE.parent / ".local-data"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--guard", type=Path, required=True)
    parser.add_argument(
        "--listing", type=Path, default=data / "icdar-2019-intake/english-members.json"
    )
    parser.add_argument("--data-root", type=Path, default=data / "icdar-2019-intake")
    parser.add_argument(
        "--witness", type=Path, default=data / "ranked-gaps/icdar-endorsement-v1.json"
    )
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.output.exists():
            raise ValueError("Use a fresh result path")
        write_json(args.output, run(args))
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.exit(2, f"Exact budget comparison failed: {exc}\n")


if __name__ == "__main__":
    main()
