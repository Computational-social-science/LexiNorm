"""Describe discordant development repairs after the frozen RFC comparison."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from verify_acl_assessment import RESERVATION, RESERVATION_SHA, acl_rows, lf_sha, sha
from verify_line_evidence import measure
from verify_ranked_gaps import parse_json, read_gaps, replay, require

ARMS = ("local", "rfc")
TIERS = ("promoted", "neutral", "demoted")
REPAIR_STATES = ("correct_edit_omitted", "correct_edit_with_collateral")


def tier(gap, attestation):
    _, _, _, closed, opened = attestation
    original, edited = (opened, closed) if gap.present else (closed, opened)
    if edited > original and edited >= 2:
        return "promoted"
    if original > edited and original >= 2:
        return "demoted"
    return "neutral"


def diagnose_side(rows, records, witness, expected, side):
    column = int(side == "clean")
    evidence = {(item[0], item[1]): item for item in witness["evidence"]}
    require(len(evidence) == len(witness["evidence"]), "Repeated evidence coordinate")
    issued = {}
    for arm in ARMS:
        by_row = defaultdict(set)
        for row, offset in witness[arm]:
            require((row, offset) in evidence, "Issued edit lacks attestation")
            by_row[row].add(offset)
        require(
            sum(map(len, by_row.values())) == len(witness[arm]),
            "Repeated issued coordinate",
        )
        issued[arm] = by_row

    discordance = {
        f"{arm}_only": {state: dict.fromkeys(TIERS, 0) for state in REPAIR_STATES}
        for arm in ARMS
    }
    oracle = Counter(
        exact_with_unchanged=0,
        exact_among_edited_arms=0,
        initially_inexact_reachable=0,
        initially_exact_reachable_among_arms=0,
    )
    flips = Counter(
        newly_harmed_by_rfc=0,
        preserved_only_by_rfc=0,
        harmed_by_both=0,
        harmed_by_both_with_shared_edit=0,
        harmed_by_both_without_shared_edit=0,
    )
    totals = {arm: Counter() for arm in ARMS}
    paired = Counter(
        exact_line_gains=0,
        exact_line_losses=0,
        new_exact_repairs=0,
        lost_exact_repairs=0,
    )
    for index, (row, record) in enumerate(zip(rows, records, strict=True)):
        original, target = row[column], row[1]
        require(
            record["index"] == index and record["source"] == row[2],
            "Ranked trace row changed",
        )
        available = {
            gap.offset: gap for gap in read_gaps(index, original, record[side])
        }
        picked = {arm: issued[arm][index] for arm in ARMS}
        outcomes, observations = {}, {}
        for arm, offsets in picked.items():
            output = replay(original, (available[offset] for offset in offsets))
            counts = measure(original, output, target, len(offsets))
            observations[arm] = counts
            totals[arm].update(counts)
            outcomes[arm] = output == target
        initially_exact = original == target
        any_exact = any(outcomes.values())
        oracle.update(
            exact_with_unchanged=initially_exact or any_exact,
            exact_among_edited_arms=any_exact,
            initially_inexact_reachable=not initially_exact and any_exact,
            initially_exact_reachable_among_arms=initially_exact and any_exact,
        )
        paired.update(
            exact_line_gains=outcomes["rfc"] > outcomes["local"],
            exact_line_losses=outcomes["rfc"] < outcomes["local"],
            new_exact_repairs=not initially_exact
            and outcomes["rfc"] > outcomes["local"],
            lost_exact_repairs=not initially_exact
            and outcomes["rfc"] < outcomes["local"],
        )
        if initially_exact:
            local_harm, rfc_harm = (not outcomes[arm] for arm in ARMS)
            flips.update(
                newly_harmed_by_rfc=rfc_harm and not local_harm,
                preserved_only_by_rfc=local_harm and not rfc_harm,
                harmed_by_both=rfc_harm and local_harm,
                harmed_by_both_with_shared_edit=(
                    rfc_harm and local_harm and bool(picked["local"] & picked["rfc"])
                ),
                harmed_by_both_without_shared_edit=(
                    rfc_harm and local_harm and not (picked["local"] & picked["rfc"])
                ),
            )
        elif (
            observations["local"]["initially_wrong_units"] == 1
            and sum(outcomes.values()) == 1
        ):
            winner, other = ("local", "rfc") if outcomes["local"] else ("rfc", "local")
            require(
                len(picked[winner]) == 1,
                "An exact single-edit repair must issue one toggle",
            )
            correct_offset = next(iter(picked[winner]))
            state = (
                "correct_edit_with_collateral"
                if correct_offset in picked[other]
                else "correct_edit_omitted"
            )
            if state == "correct_edit_with_collateral":
                require(len(picked[other]) > 1, "Collateral case lacks a second edit")
            attestation = evidence[index, correct_offset]
            discordance[f"{winner}_only"][state][
                tier(available[correct_offset], attestation)
            ] += 1

    for arm in ARMS:
        known = expected[arm]["totals"]
        require(
            all(known[field] == value for field, value in totals[arm].items()),
            "Replayed arm totals disagree with public report",
        )
    require(
        all(
            expected["rfc_vs_local"][field] == value for field, value in paired.items()
        ),
        "Replayed paired totals disagree with public report",
    )
    return {
        "one_edit_discordant_repairs": discordance,
        "initially_exact_line_transitions": flips,
        "reference_aware_row_chooser": oracle,
        "paired_rfc_vs_local": paired,
    }


def self_test():
    rows = [("abc", "ab c", "x"), ("xyz", "x yz", "y"), ("pq", "pq", "z")]
    records = [
        {
            "index": i,
            "source": source,
            "corrupt": {"gaps": gaps, "protected": [], "outputs": {}},
        }
        for i, ((_, _, source), gaps) in enumerate(
            zip(
                rows,
                [
                    [[1, False, 1, 19, 0], [2, False, 1, 19, 0]],
                    [[1, False, 1, 19, 0], [2, False, 1, 19, 0]],
                    [[1, False, 1, 19, 0]],
                ],
                strict=True,
            )
        )
    ]
    witness = {
        "evidence": [
            [0, 1, None, 0, 0],
            [0, 2, "left", 3, 0],
            [1, 1, "left", 0, 4],
            [1, 2, None, 0, 0],
            [2, 1, None, 0, 0],
        ],
        "local": [[0, 2], [1, 1], [1, 2]],
        "rfc": [[0, 1], [0, 2], [1, 1], [2, 1]],
    }
    outputs = {"local": ("ab c", "x y z", "pq"), "rfc": ("a b c", "x yz", "p q")}
    expected = {}
    for arm in ARMS:
        totals = Counter()
        for i, (original, target, _) in enumerate(rows):
            count = sum(index == i for index, _ in witness[arm])
            totals.update(measure(original, outputs[arm][i], target, count))
        expected[arm] = {"totals": totals}
    expected["rfc_vs_local"] = {
        "exact_line_gains": 1,
        "exact_line_losses": 2,
        "new_exact_repairs": 1,
        "lost_exact_repairs": 1,
    }
    result = diagnose_side(rows, records, witness, expected, "corrupt")
    discordance = result["one_edit_discordant_repairs"]
    assert discordance["local_only"]["correct_edit_with_collateral"]["demoted"] == 1
    assert discordance["rfc_only"]["correct_edit_with_collateral"]["promoted"] == 1
    assert result["initially_exact_line_transitions"]["newly_harmed_by_rfc"] == 1
    assert result["reference_aware_row_chooser"]["exact_with_unchanged"] == 3
    assert result["reference_aware_row_chooser"]["exact_among_edited_arms"] == 3


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("acl-dir", "ranked-trace", "selections", "scores", "output"):
        parser.add_argument("--" + name, type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        print("Planted RFC discordance check passed")
        return
    if not all(
        getattr(args, name)
        for name in ("acl_dir", "ranked_trace", "selections", "scores", "output")
    ):
        parser.error("Supply all replay paths or use --self-test")
    try:
        result_raw = args.scores.read_bytes()
        scores = parse_json(result_raw)
        ranked_raw = args.ranked_trace.read_bytes()
        selection_raw = args.selections.read_bytes()
        require(
            sha(ranked_raw) == scores["ranked_trace_sha256"]
            and sha(selection_raw) == scores["selection_sha256"],
            "Prior trace or selection disagrees with the verified results",
        )
        manifest = RESERVATION.read_bytes()
        require(lf_sha(manifest) == RESERVATION_SHA, "ACL reservation changed")
        rows = acl_rows(args.acl_dir, parse_json(manifest))
        records = parse_json(ranked_raw)["rows"]
        selections = parse_json(selection_raw)["sides"]
        result = {
            "version": 1,
            "scope": "Exploratory ACL development discordance",
            "verified_scores_sha256": sha(result_raw),
            "rows": len(rows),
            "sides": {
                side: diagnose_side(
                    rows,
                    records,
                    selections[side],
                    scores["sides"][side]["matched"],
                    side,
                )
                for side in ("corrupt", "clean")
            },
        }
        with args.output.open("x", encoding="utf-8", newline="\n") as output:
            output.write(json.dumps(result, sort_keys=True, indent=2) + "\n")
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(2, f"RFC discordance verification failed: {error}\n")


if __name__ == "__main__":
    main()
