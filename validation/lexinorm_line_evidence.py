"""Compare local odds with a second high-confidence gap on the same line."""

import argparse
import hashlib
import json
from collections.abc import Iterable
from pathlib import Path

from spelling_checker.gap_model import Gap, ScoredGap

RANKED_TRACE_SHA256 = "a181f172bab5f658d2971ff33b07ffb93cf19bc191e0545dd476c637802c136d"
MATCHED_BUDGETS = {"corrupt": 136, "clean": 43}


def read_ranked_gap(record: list) -> ScoredGap:
    """Decode the earlier trace's five fields without consulting text or labels."""
    if type(record) is not list or len(record) != 5:
        raise ValueError("Malformed gap record")
    offset, present, radius, opened, closed = record
    if (
        type(offset) is not int
        or offset < 1
        or type(present) is not bool
        or type(radius) is not int
        or radius not in (0, 1, 2, 3)
        or any(type(count) is not int or count < 0 for count in (opened, closed))
        or (radius == 0 and opened + closed != 0)
        or (radius > 0 and opened + closed < 8)
    ):
        raise ValueError("Invalid gap coordinates, direction, radius, or support")
    return ScoredGap(Gap(offset, present), radius, opened, closed)


def select_side(rows: Iterable[Iterable[ScoredGap]], budget: int) -> dict:
    """Return selected coordinates in the frozen global rank order for one side."""
    if type(budget) is not int or budget <= 0:
        raise ValueError("Matched issuance budget must be a positive integer")

    ranked = []
    corroborated_rows = set()
    for index, gaps in enumerate(rows):
        seen = set()
        strong = []
        for gap in gaps:
            if gap.offset in seen:
                raise ValueError(f"Duplicate gap offset on row {index}")
            seen.add(gap.offset)
            if gap.high_confidence:
                strong.append(gap)
        ranked.extend((index, gap) for gap in strong)
        if len(strong) >= 2:
            corroborated_rows.add(index)

    ranked.sort(key=lambda item: item[1].rank_key(item[0]))
    local = [[index, gap.offset] for index, gap in ranked]
    line = [coordinate for coordinate in local if coordinate[0] in corroborated_rows]
    return {
        "requested": budget,
        "matched_feasible": len(line) >= budget,
        "local": {"natural": local, "matched": local[:budget]},
        "line": {"natural": line, "matched": line[:budget]},
    }


def selection_payload(raw: bytes) -> dict:
    """Verify the frozen trace and project its row sides onto gap scores only."""
    trace_digest = hashlib.sha256(raw).hexdigest()
    if trace_digest != RANKED_TRACE_SHA256:
        raise ValueError("Frozen development ranked trace SHA-256 differs")
    trace = json.loads(raw)
    if type(trace["version"]) is not int or trace["version"] != 1:
        raise ValueError("Unexpected ranked trace version")
    rows = trace["rows"]
    if type(rows) is not list or any(
        type(row["index"]) is not int or row["index"] != index
        for index, row in enumerate(rows)
    ):
        raise ValueError("Ranked trace row order differs")

    sides = {}
    for side, budget in MATCHED_BUDGETS.items():
        scores = ((read_ranked_gap(gap) for gap in row[side]["gaps"]) for row in rows)
        sides[side] = select_side(scores, budget)
    return {"version": 1, "ranked_trace_sha256": trace_digest, "sides": sides}


def run(ranked_trace: Path, output: Path) -> dict:
    """Write a private, deterministic witness without overwriting a prior run."""
    selection = selection_payload(ranked_trace.read_bytes())
    encoded = (json.dumps(selection, sort_keys=True) + "\n").encode("utf-8")
    with output.open("xb") as stream:
        stream.write(encoded)
    return {
        "selection_sha256": hashlib.sha256(encoded).hexdigest(),
        "matched_feasible": {
            side: result["matched_feasible"]
            for side, result in selection["sides"].items()
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ranked-trace", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        summary = run(args.ranked_trace, args.output)
    except (KeyError, OSError, TypeError, ValueError) as error:
        parser.exit(2, f"Line evidence selection failed ({type(error).__name__})\n")
    print(json.dumps(summary, sort_keys=True))


if __name__ == "__main__":
    main()
