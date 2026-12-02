"""Compare frozen RFC endorsement with local controls at its observed edit budget."""

import argparse
import json
from collections import Counter
from pathlib import Path

from verify_acl_assessment import RESERVATION, RESERVATION_SHA, acl_rows, lf_sha, sha
from verify_line_evidence import BUDGETS, RANKED_SHA, compare, score_arm
from verify_ranked_gaps import parse_json, read_gaps, require

SCORES = Path(__file__).with_name("lexinorm-rfc-gap-selection-results.json")
SCORES_SHA = "7498c088d81dfe9429e734f4386f7cfb420937301fae032dc584fbf7487218f8"
SELECTION_SHA = "d45fc442f91d5782c3742d82f116fc566846d69945bc7bb45a913bfdc22f91a9"
CONTROLS = ("local", "allocation")
ARMS = ("endorsement", *CONTROLS)
GROUPS = ("singleton", "multiple")


def promotes(gap, attestation):
    _, _, _, closed, opened = attestation
    original, edited = (opened, closed) if gap.present else (closed, opened)
    return edited >= 2 and edited > original


def select(pool, evidence):
    """Rank and allocate from the input-side trace alone."""
    pool = sorted(pool, key=lambda gap: gap.rank)
    by_row = Counter(gap.row for gap in pool)
    keys = [(gap.row, gap.offset) for gap in pool]
    require(
        list(evidence) == keys and len(set(keys)) == len(keys),
        "Attestations differ from the original ranked strong pool",
    )
    groups = {key: "singleton" if by_row[key[0]] == 1 else "multiple" for key in keys}
    endorsed = [
        key for gap, key in zip(pool, keys, strict=True) if promotes(gap, evidence[key])
    ]
    quotas = Counter(groups[key] for key in endorsed)
    left = quotas.copy()
    allocated = []
    for key in keys:
        group = groups[key]
        if left[group]:
            allocated.append(key)
            left[group] -= 1
    require(not any(left.values()), "Allocation quota incomplete")
    picks = {
        "endorsement": endorsed,
        "local": keys[: len(endorsed)],
        "allocation": allocated,
    }
    counts = {}
    for arm, selected in picks.items():
        by_group = Counter(groups[key] for key in selected)
        counts[arm] = {group: by_group[group] for group in GROUPS}
        require(len(selected) == len(endorsed), "Unequal editing budgets")
    require(counts["endorsement"] == counts["allocation"], "Unequal group quotas")
    return picks, counts


def require_diagnostic(replay, frozen):
    require(replay == frozen, "Endorsement replay differs from the verified diagnostic")


def paired(rows, observations, other):
    result = compare(rows, other, observations)
    result["net_exact_lines"] = result["exact_line_gains"] - result["exact_line_losses"]
    result["control_only_one_edit_repairs"] = sum(
        previous["initially_wrong_units"] == 1
        and previous["exact_repairs"] > current["exact_repairs"]
        for previous, current in zip(other, observations, strict=True)
    )
    return result


def score_side(rows, trace, witness, prior, side):
    column = int(side == "clean")
    scoped = [(row[column], row[1], row[2]) for row in rows]
    gaps = [
        read_gaps(index, original, record[side])
        for index, ((original, _, _), record) in enumerate(
            zip(scoped, trace, strict=True)
        )
    ]
    candidates = [{gap.offset: gap for gap in line} for line in gaps]
    pool = [gap for line in gaps for gap in line if gap.passes]
    evidence = {(item[0], item[1]): item for item in witness["evidence"]}
    require(
        len(evidence) == len(witness["evidence"]), "Repeated attestation coordinate"
    )
    picks, counts = select(pool, evidence)
    budget = len(picks["endorsement"])
    if prior["matched"] is not None:
        frozen_rfc = witness["rfc"]
        prefix_length = min(budget, len(frozen_rfc))
        require(
            [list(key) for key in picks["endorsement"][:prefix_length]]
            == frozen_rfc[:prefix_length],
            "Endorsed coordinates disagree with the previous RFC prefix",
        )
    endorsed, observations = score_arm(scoped, candidates, picks["endorsement"])
    require_diagnostic(endorsed, prior["promoted_only_diagnostic"])
    result = {
        "requested_edits": budget,
        "strong_pool": len(pool),
        "issued_by_anomaly_group": counts,
        "prior_diagnostic_exact_replay": True,
        "endorsement": endorsed,
        "matched": None,
        "previous_fixed_budget": {},
    }
    for arm in ("local", "rfc", "allocation"):
        if prior["matched"] is None:
            break
        reference, previous = score_arm(scoped, candidates, witness[arm])
        require(
            reference["totals"] == prior["matched"][arm]["totals"],
            "Previous matched totals differ",
        )
        comparison = paired(scoped, observations, previous)
        result["previous_fixed_budget"][arm] = {
            "earlier_exact_repairs": reference["totals"]["exact_repairs"],
            "lost_exact_repairs": comparison["lost_exact_repairs"],
            "all_earlier_repairs_retained": comparison["lost_exact_repairs"] == 0,
        }
    if budget:
        result["matched"] = {}
        for arm in CONTROLS:
            scored, other = score_arm(scoped, candidates, picks[arm])
            result["matched"][arm] = scored
            result["matched"][f"endorsement_vs_{arm}"] = {
                **paired(scoped, observations, other),
                "same_selected_coordinates": set(picks[arm])
                == set(picks["endorsement"]),
            }
    return result


def decision(sides):
    ocr, clean = (sides[side] for side in BUDGETS)
    if not all(report["requested_edits"] > 0 for report in sides.values()):
        return {"status": "INDETERMINATE", "criteria": None}
    criteria = {
        "more_ocr_one_edit_repairs": all(
            ocr["endorsement"]["by_initial_wrong_units"]["one"]["exact_repairs"]
            > ocr["matched"][arm]["by_initial_wrong_units"]["one"]["exact_repairs"]
            for arm in CONTROLS
        ),
        "no_more_ocr_correct_gaps_damaged": all(
            ocr["endorsement"]["totals"]["introduced_correct_gap_errors"]
            <= ocr["matched"][arm]["totals"]["introduced_correct_gap_errors"]
            for arm in CONTROLS
        ),
        "no_more_clean_lines_altered": all(
            clean["endorsement"]["totals"]["lines_changed"]
            <= clean["matched"][arm]["totals"]["lines_changed"]
            for arm in CONTROLS
        ),
    }
    return {
        "status": "PASS" if all(criteria.values()) else "FAIL",
        "criteria": criteria,
    }


def run(args):
    scores_raw = args.scores.read_bytes()
    ranked_raw = args.ranked_trace.read_bytes()
    selection_raw = args.selections.read_bytes()
    manifest = RESERVATION.read_bytes()
    require(lf_sha(scores_raw) == SCORES_SHA, "Verified diagnostic digest differs")
    require(sha(ranked_raw) == RANKED_SHA, "Frozen ranked trace digest differs")
    require(sha(selection_raw) == SELECTION_SHA, "Frozen RFC selection digest differs")
    require(lf_sha(manifest) == RESERVATION_SHA, "ACL reservation digest differs")
    rows = acl_rows(args.acl_dir, parse_json(manifest))
    scores = parse_json(scores_raw)
    require(
        scores["ranked_trace_sha256"] == RANKED_SHA
        and scores["selection_sha256"] == SELECTION_SHA
        and scores["reservation_sha256_lf"] == RESERVATION_SHA,
        "Prior result identities differ",
    )
    records = parse_json(ranked_raw)["rows"]
    require(
        len(rows) == len(records) == scores["rows"]
        and all(
            record["index"] == i and record["source"] == row[2]
            for i, (row, record) in enumerate(zip(rows, records, strict=True))
        ),
        "Ranked trace identity differs",
    )
    witness = parse_json(selection_raw)["sides"]
    sides = {
        side: score_side(rows, records, witness[side], scores["sides"][side], side)
        for side in BUDGETS
    }
    result = {
        "version": 1,
        "scope": "Secondary analysis on previously exposed ACL development rows",
        "eligibility": "Development evidence only. Fresh-source validation is pending.",
        "prior_verified_scores_sha256_lf": SCORES_SHA,
        "ranked_trace_sha256": RANKED_SHA,
        "selection_sha256": SELECTION_SHA,
        "reservation_sha256_lf": RESERVATION_SHA,
        "rows": len(rows),
        "source_files": len({row[2] for row in rows}),
        "sides": sides,
        "development_gate": decision(sides),
    }
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(result, indent=2, sort_keys=True) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("acl-dir", "ranked-trace", "selections", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--scores", type=Path, default=SCORES)
    try:
        run(parser.parse_args())
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(2, f"RFC abstention replay failed: {error}\n")


if __name__ == "__main__":
    main()
