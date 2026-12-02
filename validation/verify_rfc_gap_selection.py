"""Verify RFC evidence from corpus text and score frozen ACL development selections."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from verify_acl_assessment import RESERVATION, RESERVATION_SHA, acl_rows, lf_sha, sha
from verify_context_counts import flanks, words_in_runs
from verify_line_evidence import BUDGETS, RANKED_SHA, compare, score_arm
from verify_ranked_gaps import CORPUS_SHA, parse_json, read_gaps, require

RFC_CORPUS_SHA = "9a2576e14d7215e964707c5248973cf8c51a1d0a94d4513d3f43cf76de8525c3"
RFC_INDEX_SHA = "701ae6afa7c1c577fc4cdf30e6015225b7d7ee2809ee43f6ad6f6989518e2efe"
POLICIES = ("local", "rfc", "allocation")
CONTROLS = ("local", "allocation")
TIERS = {-1: "demoted", 0: "neutral", 1: "promoted"}
ASCII_LETTERS = re.compile(r"[A-Za-z]+")


def contexts(original, gap):
    """Independently locate the two maximal parts and look up usable anchors."""
    right = gap.offset + gap.present
    parts = list(ASCII_LETTERS.finditer(original))
    left_part = next(part for part in parts if part.start() < gap.offset <= part.end())
    right_part = next(part for part in parts if part.start() <= right < part.end())
    return flanks(
        {
            "text": original[: gap.offset] + original[right:],
            "start": left_part.start(),
            "end": right_part.end() - gap.present,
            "first": original[left_part.start() : gap.offset],
            "second": original[right : right_part.end()],
        }
    )


def recount(corpus, grams, documents):
    """Count requested exact 2- and 3-grams at most once per normalized document."""
    ids, signatures = set(), set()
    counts = Counter()
    for raw in corpus.splitlines():
        row = parse_json(raw)
        identifier, body = row["id"], row["text"]
        require(
            isinstance(identifier, str)
            and bool(identifier.strip())
            and identifier not in ids
            and isinstance(body, str),
            "Invalid or duplicate RFC corpus document",
        )
        ids.add(identifier)
        runs = tuple(tuple(word for word, _, _ in run) for run in words_in_runs(body))
        if runs in signatures:
            continue
        signatures.add(runs)
        found = set()
        for run in runs:
            for width in (2, 3):
                for start in range(len(run) - width + 1):
                    gram = " ".join(run[start : start + width])
                    if gram in grams:
                        found.add(gram)
        counts.update(found)
    require(
        (len(ids), len(signatures)) == documents,
        "RFC input or distinct document count differs",
    )
    return counts


def coordinate(gap):
    return [gap.row, gap.offset]


def evidence_for(gap, flanks_by_side, frequency):
    options = [
        (label, frequency.get(closed, 0), frequency.get(opened, 0))
        for label in ("left", "right")
        if label in flanks_by_side
        for _, closed, opened in [flanks_by_side[label]]
    ]
    flank, closed, opened = max(
        options, key=lambda option: max(option[1:]), default=(None, 0, 0)
    )
    original, edited = (opened, closed) if gap.present else (closed, opened)
    tier = int(edited >= 2 and edited > original) - int(
        original >= 2 and original > edited
    )
    return [*coordinate(gap), flank, closed, opened], tier


def choose(gaps, queries, frequency, budget):
    evidence, tiers = {}, {}
    anomaly_counts = Counter(gap.row for gap in gaps)
    for gap in gaps:
        evidence[gap], tiers[gap] = evidence_for(gap, queries[gap], frequency)
    feasible = len(gaps) >= budget > 0
    chosen = {policy: [] for policy in POLICIES}
    if feasible:
        chosen["local"] = gaps[:budget]
        chosen["rfc"] = sorted(gaps, key=lambda gap: (-tiers[gap], gap.rank))[:budget]
        quotas = Counter(anomaly_counts[gap.row] == 1 for gap in chosen["rfc"])
        for gap in gaps:
            singleton = anomaly_counts[gap.row] == 1
            if quotas[singleton]:
                chosen["allocation"].append(gap)
                quotas[singleton] -= 1
        require(
            not any(quotas.values()), "Allocation control did not fill the RFC quotas"
        )
    expected = {
        "requested": budget,
        "matched_feasible": feasible,
        "evidence": list(evidence.values()),
        **{
            policy: [coordinate(gap) for gap in picks]
            for policy, picks in chosen.items()
        },
    }
    return expected, chosen, tiers, anomaly_counts


def exposure(gaps, tiers, anomaly_counts):
    result = {
        group: dict.fromkeys(TIERS.values(), 0) for group in ("singleton", "multiple")
    }
    for gap in gaps:
        group = "singleton" if anomaly_counts[gap.row] == 1 else "multiple"
        result[group][TIERS[tiers[gap]]] += 1
    return result


def compare_subset(rows, observations, indices):
    subset = [rows[index] for index in indices]
    return {
        "rows": len(subset),
        "source_files": len({source for _, _, source in subset}),
        **{
            "rfc_vs_"
            + control: compare(
                subset,
                [observations[control][index] for index in indices],
                [observations["rfc"][index] for index in indices],
            )
            for control in CONTROLS
        },
    }


def score_side(rows, candidates, strong, witness, queries, frequency, budget, flagged):
    expected, chosen, tiers, anomaly_counts = choose(strong, queries, frequency, budget)
    require(
        json.dumps(witness, sort_keys=True) == json.dumps(expected, sort_keys=True),
        "RFC count, tier ordering or allocation witness differs",
    )
    natural, _ = score_arm(rows, candidates, [coordinate(gap) for gap in strong])
    promoted = [gap for gap in strong if tiers[gap] == 1]
    diagnostic, _ = score_arm(rows, candidates, [coordinate(gap) for gap in promoted])
    result = {
        "requested": budget,
        "matched_feasible": expected["matched_feasible"],
        "pool_exposure": exposure(strong, tiers, anomaly_counts),
        "natural_all_policies": natural,
        "promoted_only_diagnostic": diagnostic,
        "matched": None,
    }
    if not expected["matched_feasible"]:
        return result

    scores, observations = {}, {}
    for policy, picks in chosen.items():
        scores[policy], observations[policy] = score_arm(
            rows, candidates, [coordinate(gap) for gap in picks]
        )
        scores[policy]["issued_exposure"] = exposure(picks, tiers, anomaly_counts)
    reference = set(chosen["rfc"])
    grouped = {rows[index][2] for index in (flagged or ())}
    full_group_indices = [
        i for i, (_, _, source) in enumerate(rows) if source in grouped
    ]
    result["matched"] = {
        **scores,
        **{
            "rfc_vs_"
            + policy: {
                **compare(rows, observations[policy], observations["rfc"]),
                "same_selected_coordinates": reference == set(chosen[policy]),
            }
            for policy in CONTROLS
        },
        "overlap_sensitivity": (
            {
                "flagged_rows": compare_subset(rows, observations, sorted(flagged)),
                "flagged_source_groups": compare_subset(
                    rows, observations, full_group_indices
                ),
                "other_source_groups": compare_subset(
                    rows,
                    observations,
                    [
                        i
                        for i, (_, _, source) in enumerate(rows)
                        if source not in grouped
                    ],
                ),
            }
            if flagged is not None
            else None
        ),
    }
    return result


def decision(sides):
    if not all(side["matched_feasible"] for side in sides.values()):
        return {"status": "INFEASIBLE", "criteria": None, "lost_exact_repairs": None}
    corrupt, clean = (sides[side]["matched"] for side in BUDGETS)
    rfc = corrupt["rfc"]
    criteria = {
        "more_one_edit_exact_repairs_than_both_controls": all(
            rfc["by_initial_wrong_units"]["one"]["exact_repairs"]
            > corrupt[control]["by_initial_wrong_units"]["one"]["exact_repairs"]
            for control in CONTROLS
        ),
        "positive_exact_line_net_vs_unchanged": rfc["totals"]["net_exact_vs_unchanged"]
        > 0,
        "no_more_correct_gaps_damaged_than_either_control": all(
            rfc["totals"]["introduced_correct_gap_errors"]
            <= corrupt[control]["totals"]["introduced_correct_gap_errors"]
            for control in CONTROLS
        ),
        "no_more_clean_lines_altered_than_either_control": all(
            clean["rfc"]["totals"]["lines_changed"]
            <= clean[control]["totals"]["lines_changed"]
            for control in CONTROLS
        ),
    }
    return {
        "status": "PASS" if all(criteria.values()) else "FAIL",
        "criteria": criteria,
        "lost_exact_repairs": {
            control: corrupt["rfc_vs_" + control]["lost_exact_repairs"]
            for control in CONTROLS
        },
    }


def verify(
    rows,
    ranked,
    corpus,
    witness,
    *,
    overlap_rows=None,
    budgets=BUDGETS,
    documents=(990, 990),
):
    """Authenticate reconstructed choices before comparing them to the reference."""
    records = ranked["rows"]
    require(
        type(ranked["version"]) is int
        and ranked["version"] == 1
        and ranked["corpus_sha256"] == CORPUS_SHA
        and bool(rows)
        and len(records) == len(rows),
        "Ranked trace identity or row count differs",
    )
    require(
        set(witness) == {"version", "ranked_trace_sha256", "rfc_index_sha256", "sides"}
        and type(witness["version"]) is int
        and witness["version"] == 1
        and witness["ranked_trace_sha256"] == RANKED_SHA
        and witness["rfc_index_sha256"] == RFC_INDEX_SHA
        and set(witness["sides"]) == set(BUDGETS),
        "RFC selection witness identity differs",
    )
    if overlap_rows is not None:
        require(
            all(type(i) is int and 0 <= i < len(rows) for i in overlap_rows),
            "Overlap row index outside development reservation",
        )
        overlap_rows = frozenset(overlap_rows)
    for index, (row, record) in enumerate(zip(rows, records, strict=True)):
        require(
            type(record["index"]) is int
            and record["index"] == index
            and record["source"] == row[2],
            "Ranked trace row or source identity differs",
        )
    prepared, terms = {}, set()
    for side in BUDGETS:
        data = [(row[int(side == "clean")], row[1], row[2]) for row in rows]
        all_gaps = [
            read_gaps(index, original, record[side])
            for index, ((original, _, _), record) in enumerate(
                zip(data, records, strict=True)
            )
        ]
        strong = sorted(
            (gap for line in all_gaps for gap in line if gap.passes),
            key=lambda gap: gap.rank,
        )
        queries = {gap: contexts(data[gap.row][0], gap) for gap in strong}
        terms.update(
            gram
            for query in queries.values()
            for _, c, o in query.values()
            for gram in (c, o)
        )
        prepared[side] = (
            data,
            [{gap.offset: gap for gap in line} for line in all_gaps],
            strong,
            queries,
        )
    frequency = recount(corpus, terms, documents)
    sides = {}
    for side, (data, candidates, strong, queries) in prepared.items():
        sides[side] = score_side(
            data,
            candidates,
            strong,
            witness["sides"][side],
            queries,
            frequency,
            budgets[side],
            overlap_rows,
        )
    return {
        "rows": len(rows),
        "source_files": len({source for _, _, source in rows}),
        "rfc_document_recount": {
            "input_documents": documents[0],
            "unique_documents": documents[1],
            "distinct_ngrams": len(terms),
        },
        "sides": sides,
        "development_gate": decision(sides),
    }


def overlap_indices(raw, summary, rows):
    require(
        type(summary["version"]) is int
        and summary["version"] == 1
        and sha(raw) == summary["private_sha256"],
        "Overlap receipt digest or version differs",
    )
    private = parse_json(raw)
    require(
        type(private["version"]) is int and private["version"] == 1,
        "Overlap row witness version differs",
    )
    flagged = set()
    for method in ("full_window", "eight_tokens"):
        matches = private["acl_vs_rfc"][method]
        counts = summary["acl_vs_rfc"][method]
        group = set()
        for side in BUDGETS:
            indices = matches[side]
            require(
                type(indices) is list
                and all(type(i) is int and 0 <= i < len(rows) for i in indices)
                and sorted(set(indices)) == indices
                and len(indices) == counts["sides_by_input"][side],
                "Overlap side counts or row identifiers differ",
            )
            group.update(indices)
        require(
            len(group) == counts["rows"]
            and len({rows[index][2] for index in group}) == counts["source_files"],
            "Overlap aggregate row or source counts differ",
        )
        flagged.update(group)
    return flagged


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("acl-dir", "ranked-trace", "rfc-corpus", "selections", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument(
        "--overlap-rows", type=Path, help="Private row witness from the overlap scanner"
    )
    parser.add_argument(
        "--overlap-summary",
        type=Path,
        help="Public aggregate receipt for the row witness",
    )
    args = parser.parse_args()
    try:
        ranked, corpus, witness = (
            getattr(args, name).read_bytes()
            for name in ("ranked_trace", "rfc_corpus", "selections")
        )
        reservation = RESERVATION.read_bytes()
        require(
            lf_sha(reservation) == RESERVATION_SHA, "ACL reservation digest differs"
        )
        require(sha(ranked) == RANKED_SHA, "Ranked trace digest differs")
        require(sha(corpus) == RFC_CORPUS_SHA, "RFC corpus digest differs")
        rows = acl_rows(args.acl_dir, parse_json(reservation))
        require(
            len(rows) == 500 and sum(a != b for a, b, _ in rows) == 203,
            "ACL development denominators differ",
        )
        require(
            (args.overlap_rows is None) == (args.overlap_summary is None),
            "Provide both the overlap row witness and its aggregate receipt",
        )
        overlap = (
            args.overlap_rows.read_bytes() if args.overlap_rows is not None else None
        )
        flagged = (
            overlap_indices(
                overlap, parse_json(args.overlap_summary.read_bytes()), rows
            )
            if overlap is not None
            else None
        )
        result = {
            "version": 1,
            "scope": "Previously exposed ACL development rows",
            "ranked_trace_sha256": RANKED_SHA,
            "rfc_corpus_sha256": RFC_CORPUS_SHA,
            "rfc_index_sha256": RFC_INDEX_SHA,
            "reservation_sha256_lf": RESERVATION_SHA,
            "selection_sha256": sha(witness),
            "overlap_rows_sha256": sha(overlap) if overlap is not None else None,
            **verify(
                rows,
                parse_json(ranked),
                corpus,
                parse_json(witness),
                overlap_rows=flagged,
            ),
        }
        with args.output.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(result, indent=2, sort_keys=True) + "\n")
    except (OSError, TypeError, ValueError, KeyError, StopIteration) as error:
        parser.exit(2, f"RFC evidence verification failed: {error}\n")


if __name__ == "__main__":
    main()
