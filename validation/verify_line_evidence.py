"""Independently reconstruct line-gated choices and score the ACL development replay."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

import lexinorm_acl_assessment as acl
from verify_acl_assessment import gaps
from verify_ranked_gaps import CORPUS_SHA, parse_json, read_gaps, replay, require

RANKED_SHA = "a181f172bab5f658d2971ff33b07ffb93cf19bc191e0545dd476c637802c136d"
BUDGETS = {"corrupt": 136, "clean": 43}
POLICIES = ("local", "line")
STRATA = ("zero", "one", "multiple")
FIELDS = (
    "rows",
    "edits_issued",
    "lines_changed",
    "initially_wrong_gaps",
    "initially_wrong_units",
    "introduced_correct_gap_errors",
    "resolved_wrong_gaps",
    "partially_repaired_wrong_gaps",
    "repaired_units",
    "damaged_units",
    "remaining_wrong_gaps",
    "remaining_wrong_units",
    "exact_lines",
    "exact_repairs",
    "exact_losses",
    "preserved_initially_exact_lines",
)


def choose(gaps_by_row, requested):
    """Reconstruct both policies from candidates before consulting the reference."""
    by_row = [[gap for gap in row if gap.passes] for row in gaps_by_row]
    local = sorted((gap for row in by_row for gap in row), key=lambda gap: gap.rank)
    line = [gap for gap in local if len(by_row[gap.row]) > 1]
    return {
        "requested": requested,
        "matched_feasible": len(line) >= requested > 0,
        **{
            policy: {
                "natural": [[gap.row, gap.offset] for gap in candidates],
                "matched": [[gap.row, gap.offset] for gap in candidates[:requested]],
            }
            for policy, candidates in zip(POLICIES, (local, line), strict=True)
        },
    }


def measure(original, output, target, issued):
    """Score ASCII-space positions and absolute space-count distance separately."""
    stream = target.replace(" ", "")
    require(
        original.replace(" ", "") == output.replace(" ", "") == stream,
        "Non-space streams differ",
    )
    before, after, gold = map(gaps, (original, output, target))
    observed = Counter(dict.fromkeys(FIELDS, 0))
    for position in before.keys() | after.keys() | gold.keys():
        old = abs(before[position] - gold[position])
        new = abs(after[position] - gold[position])
        observed["initially_wrong_gaps"] += int(old > 0)
        observed["initially_wrong_units"] += old
        observed["introduced_correct_gap_errors"] += int(old == 0 and new > 0)
        observed["resolved_wrong_gaps"] += int(old > 0 and new == 0)
        observed["partially_repaired_wrong_gaps"] += int(0 < new < old)
        observed["repaired_units"] += max(0, old - new)
        observed["damaged_units"] += max(0, new - old)
        observed["remaining_wrong_gaps"] += int(new > 0)
        observed["remaining_wrong_units"] += new
    require(
        observed["repaired_units"] + observed["damaged_units"] == issued,
        "Unit-distance changes do not account for issued toggles",
    )
    observed.update(
        rows=1,
        edits_issued=issued,
        lines_changed=int(output != original),
        exact_lines=int(output == target),
        exact_repairs=int(original != target and output == target),
        exact_losses=int(original == target and output != target),
        preserved_initially_exact_lines=int(original == output == target),
    )
    return observed


def score_arm(rows, candidates, selected):
    by_row = defaultdict(list)
    for index, offset in selected:
        by_row[index].append(candidates[index][offset])
    totals = Counter(dict.fromkeys(FIELDS, 0))
    strata = {stratum: Counter(dict.fromkeys(FIELDS, 0)) for stratum in STRATA}
    observations = []
    for index, (original, target, _) in enumerate(rows):
        chosen = by_row[index]
        observation = measure(original, replay(original, chosen), target, len(chosen))
        observations.append(observation)
        totals.update(observation)
        stratum = STRATA[min(observation["initially_wrong_units"], 2)]
        strata[stratum].update(observation)
    totals["net_exact_vs_unchanged"] = totals["exact_repairs"] - totals["exact_losses"]
    return {"totals": totals, "by_initial_wrong_units": strata}, observations


def compare(rows, local, line):
    paired = Counter(
        exact_line_gains=0,
        exact_line_losses=0,
        new_exact_repairs=0,
        lost_exact_repairs=0,
    )
    source_harm = Counter()
    for (_, _, source), before, after in zip(rows, local, line, strict=True):
        paired.update(
            exact_line_gains=int(after["exact_lines"] > before["exact_lines"]),
            exact_line_losses=int(after["exact_lines"] < before["exact_lines"]),
            new_exact_repairs=int(after["exact_repairs"] > before["exact_repairs"]),
            lost_exact_repairs=int(after["exact_repairs"] < before["exact_repairs"]),
        )
        source_harm[source] += (
            after["introduced_correct_gap_errors"]
            - before["introduced_correct_gap_errors"]
        )
    return {
        **paired,
        "correct_gap_error_difference": sum(source_harm.values()),
        "sources_with_fewer_correct_gap_errors": sum(
            n < 0 for n in source_harm.values()
        ),
        "sources_with_equal_correct_gap_errors": sum(
            n == 0 for n in source_harm.values()
        ),
        "sources_with_more_correct_gap_errors": sum(
            n > 0 for n in source_harm.values()
        ),
    }


def score_side(rows, ranked_records, recorded, requested, side):
    column = int(side == "clean")
    side_rows = [(row[column], row[1], row[2]) for row in rows]
    per_row = [
        read_gaps(index, original, record[side])
        for index, ((original, _, _), record) in enumerate(
            zip(side_rows, ranked_records, strict=True)
        )
    ]
    expected = choose(per_row, requested)
    # Canonical JSON distinguishes boolean values from integer coordinates.
    require(
        json.dumps(recorded, sort_keys=True) == json.dumps(expected, sort_keys=True),
        f"Ranked selection differs on the {side} side",
    )
    candidates = [{gap.offset: gap for gap in row} for row in per_row]
    result = {
        "requested": requested,
        "matched_feasible": expected["matched_feasible"],
        "available_edits": {
            policy: len(expected[policy]["natural"]) for policy in POLICIES
        },
    }
    for coverage in ("natural", "matched"):
        if coverage == "matched" and not expected["matched_feasible"]:
            result[coverage] = None
            continue
        arms, observations = {}, {}
        for policy in POLICIES:
            arms[policy], observations[policy] = score_arm(
                side_rows, candidates, expected[policy][coverage]
            )
        result[coverage] = {
            **arms,
            "line_vs_local": compare(
                side_rows, observations["local"], observations["line"]
            ),
        }
    return result


def decision(sides):
    if any(not sides[side]["matched_feasible"] for side in BUDGETS):
        return {"status": "INFEASIBLE", "criteria": None}
    corrupt = sides["corrupt"]["matched"]
    clean = sides["clean"]["matched"]
    local, line = (corrupt[policy]["totals"] for policy in POLICIES)
    criteria = {
        "fewer_introduced_correct_gap_errors": (
            line["introduced_correct_gap_errors"]
            < local["introduced_correct_gap_errors"]
        ),
        "positive_exact_line_net_vs_unchanged": line["net_exact_vs_unchanged"] > 0,
        "no_decline_in_exact_repairs": line["exact_repairs"] >= local["exact_repairs"],
        "no_increase_in_altered_reference_lines": (
            clean["line"]["totals"]["lines_changed"]
            <= clean["local"]["totals"]["lines_changed"]
        ),
    }
    return {
        "status": "PASS" if all(criteria.values()) else "FAIL",
        "criteria": criteria,
    }


def calculate(rows, ranked, witness, ranked_sha, budgets=BUDGETS):
    records = ranked["rows"]
    require(
        type(ranked["version"]) is int
        and ranked["version"] == 1
        and ranked["corpus_sha256"] == CORPUS_SHA
        and len(rows) == len(records)
        and bool(rows),
        "Ranked trace version, training corpus, or row count differs",
    )
    require(
        set(witness) == {"version", "ranked_trace_sha256", "sides"}
        and type(witness["version"]) is int
        and witness["version"] == 1
        and witness["ranked_trace_sha256"] == ranked_sha
        and set(witness["sides"]) == set(BUDGETS),
        "Selection witness provenance or schema differs",
    )
    for index, ((corrupt, target, source), record) in enumerate(
        zip(rows, records, strict=True)
    ):
        require(
            type(record["index"]) is int
            and record["index"] == index
            and record["source"] == source,
            f"Ranked row identity differs at row {index}",
        )
        require(
            corrupt.replace(" ", "") == target.replace(" ", ""),
            f"Non-space streams differ at row {index}",
        )
    sides = {
        side: score_side(rows, records, witness["sides"][side], budgets[side], side)
        for side in BUDGETS
    }
    return {
        "rows": len(rows),
        "source_files": len({source for _, _, source in rows}),
        "sides": sides,
        "development_gate": decision(sides),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("acl-dir", "ranked-trace", "selections", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    try:
        ranked = args.ranked_trace.read_bytes()
        require(acl.sha(ranked) == RANKED_SHA, "Frozen ranked trace digest differs")
        rows = acl.inputs(args.acl_dir)
        require(
            sum(corrupt != target for corrupt, target, _ in rows) == 203,
            "Reserved ACL denominators differ",
        )
        witness = args.selections.read_bytes()
        report = {
            "version": 1,
            "scope": "Previously exposed ACL development rows",
            "ranked_trace_sha256": RANKED_SHA,
            "selection_sha256": acl.sha(witness),
            "reservation_sha256_lf": acl.RESERVATION_SHA,
            **calculate(rows, parse_json(ranked), parse_json(witness), RANKED_SHA),
        }
        with args.output.open("x", encoding="utf-8", newline="\n") as output:
            output.write(json.dumps(report, indent=2, sort_keys=True) + "\n")
    except (KeyError, TypeError, ValueError, OSError) as error:
        parser.exit(2, f"Line-evidence verification incomplete: {error}\n")


if __name__ == "__main__":
    main()
