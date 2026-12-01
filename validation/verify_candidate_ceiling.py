"""Independently verify candidate ceilings on the reserved ACL development rows."""

import argparse
import json
from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path

from verify_acl_assessment import RESERVATION, RESERVATION_SHA, acl_rows, lf_sha, sha
from verify_spacing_factorial import EXECUTION_FIELDS

PRIOR_SHA = "abf44dbe67e8b7ae5f84480ffb1a5a471e5ecd4b5ae847b39eea3e9f2c1fcecf"
SIDES = ("corrupt", "clean")
FIELDS = {
    "raw",
    "selected",
    "raw_exact",
    "selected_exact",
    "boundary",
    "joins",
    "splits",
}
STAGES = (
    "unreachable_raw",
    "lost_at_arbitration",
    "lost_at_application",
    "actual_exact",
)
LIMIT = 12
TRACE_METADATA = {
    **EXECUTION_FIELDS,
    "acl_reservation_sha256_lf": RESERVATION_SHA,
    "prior_trace_sha256": PRIOR_SHA,
}


@dataclass(frozen=True)
class Proposal:
    start: int
    end: int
    replacement: str
    gap: int
    direction: int


def require(condition, message):
    if not condition:
        raise ValueError(message)


def parse_json(raw):
    def object_from_pairs(items):
        result = dict(items)
        require(len(result) == len(items), "Duplicate JSON field")
        return result

    return json.loads(raw, object_pairs_hook=object_from_pairs)


def space_widths(text):
    """Index runs by the number of preceding non-space characters."""
    widths = [0]
    for character in text:
        if character == " ":
            widths[-1] += 1
        else:
            widths.append(0)
    return widths


def proposals(original, witness):
    require(type(witness) is list, "Malformed proposal list")
    result = []
    for edit in witness:
        require(type(edit) is list and len(edit) == 3, "Malformed proposal")
        start, end, replacement = edit
        require(
            type(start) is int
            and type(end) is int
            and type(replacement) is str
            and 0 <= start < end <= len(original),
            "Invalid proposal offsets or replacement",
        )
        removed = original[start:end]
        require(
            removed.replace(" ", "") == replacement.replace(" ", "")
            and sorted((removed.count(" "), replacement.count(" "))) == [0, 1],
            "Proposal must retain the non-space sequence and change one ASCII space",
        )
        spaced = removed if " " in removed else replacement
        cut = spaced.index(" ")
        require(0 < cut < len(spaced) - 1, "Proposal gap must be interior to its span")
        gap = len(original[:start].replace(" ", "")) + cut
        result.append(
            Proposal(start, end, replacement, gap, -1 if spaced == removed else 1)
        )
    return result


def apply(original, edits):
    cursor = 0
    pieces = []
    for edit in edits:
        require(cursor <= edit.start, "Selected proposals overlap or are unordered")
        pieces.extend((original[cursor : edit.start], edit.replacement))
        cursor = edit.end
    return "".join((*pieces, original[cursor:]))


def max_disjoint(edits):
    """Earliest finish maximizes the cardinality of a set of disjoint intervals."""
    cursor = count = 0
    for edit in sorted(edits, key=lambda edit: edit.end):
        if cursor <= edit.start:
            cursor = edit.end
            count += 1
    return count


def gap_oracle(original, target, edits):
    before = space_widths(original)
    after = space_widths(target)
    # Local shape checks ensure each proposal contains both characters flanking
    # its gap. Thus a compatible subset can contribute at most one unit per gap.
    # A split needs original gap width zero, and a join needs width one.
    require(
        all(before[edit.gap] == (edit.direction == -1) for edit in edits),
        "Proposal direction disagrees with the original gap width",
    )
    wanted = {
        gap: width - previous
        for gap, (previous, width) in enumerate(zip(before, after, strict=True))
        if width != previous
    }
    signs = {1: "insert", -1: "delete"}
    needed = Counter()
    covered_gaps = {direction: set() for direction in signs}
    relevant = []
    for width in wanted.values():
        needed[signs[1 if width > 0 else -1]] += abs(width)
    for edit in edits:
        if wanted.get(edit.gap, 0) * edit.direction > 0:
            covered_gaps[edit.direction].add(edit.gap)
            relevant.append(edit)

    metrics = Counter(
        required_units=sum(needed.values()),
        multi_space_magnitude_gaps=sum(abs(width) > 1 for width in wanted.values()),
        absent_operation_gaps=len(wanted) - sum(map(len, covered_gaps.values())),
    )
    for direction, name in signs.items():
        units = needed[name]
        metrics[f"required_{name}_units"] = units
        metrics[f"uncovered_{name}_units"] = units - len(covered_gaps[direction])
        metrics[f"minimum_uncovered_{name}_units_with_compatibility"] = (
            units
            - max_disjoint(edit for edit in relevant if edit.direction == direction)
        )

    compatible = max_disjoint(relevant)
    metrics["minimum_uncovered_units_with_compatibility"] = (
        metrics["required_units"] - compatible
    )
    metrics["additional_units_lost_to_conflicts"] = (
        sum(map(len, covered_gaps.values())) - compatible
    )
    # Every exact subset must use one unit at each needed gap and cannot carry
    # extra edits. The unrestricted minimum cost is therefore the unit deficit.
    return (
        None if metrics["minimum_uncovered_units_with_compatibility"] else compatible
    ), metrics


def literal_minimum(original, target, edits):
    """Enumerate feasible subsets using original offsets and compare literal text."""
    ordered = sorted(
        set(edits), key=lambda edit: (edit.start, edit.end, edit.replacement)
    )
    if len(ordered) > LIMIT:
        return False, None

    def visit(index, cursor, emitted, count):
        if not target.startswith(emitted):
            return None
        if index == len(ordered):
            return count if emitted + original[cursor:] == target else None
        edit = ordered[index]
        best = visit(index + 1, cursor, emitted, count)
        if cursor <= edit.start:
            applied = visit(
                index + 1,
                edit.end,
                emitted + original[cursor : edit.start] + edit.replacement,
                count + 1,
            )
            if applied is not None and (best is None or applied < best):
                best = applied
        return best

    return True, visit(0, 0, "", 0)


def verify_side(original, target, witness, prior):
    require(type(witness) is dict and set(witness) == FIELDS, "Malformed side witness")
    require(type(prior) is dict, "Malformed prior side")
    require(
        prior.get("input") == original
        and prior.get("noop") == original
        and prior.get("edits") == witness["selected"]
        and prior.get("boundary") == witness["boundary"],
        "Selected edits or boundary differs from prior",
    )
    raw = proposals(original, witness["raw"])
    selected = proposals(original, witness["selected"])
    require(set(selected) <= set(raw), "Selected proposals missing from raw pool")
    outputs = {
        "boundary": apply(original, selected),
        "joins": apply(original, [edit for edit in selected if edit.direction == -1]),
        "splits": apply(original, [edit for edit in selected if edit.direction == 1]),
    }
    require(
        all(witness[name] == value for name, value in outputs.items()),
        "Literal boundary, joins or splits replay differs",
    )
    costs = {}
    diagnostics = {}
    counters = Counter(initially_exact=(original == target))
    for name, edits in (("raw", raw), ("selected", selected)):
        cost, metrics = gap_oracle(original, target, edits)
        checked, literal = literal_minimum(original, target, edits)
        require(
            not checked or literal == cost, "Gap and literal subset oracles disagree"
        )
        require(
            witness[f"{name}_exact"] is (cost is not None),
            "Claimed oracle flag differs",
        )
        counters[f"{name}_literal_crosschecks"] = checked
        counters[f"{name}_reachable"] = cost is not None
        counters[f"{name}_proposals"] = len(edits)
        counters[f"{name}_multiple_candidate_rows"] = len(edits) > 1
        counters[f"{name}_multiple_distinct_candidate_rows"] = len(set(edits)) > 1
        costs[name] = cost
        diagnostics[name] = metrics
    actual = outputs["boundary"] == target
    budgeted = costs["raw"] is not None and costs["raw"] <= len(selected)
    require(
        actual
        <= counters["selected_reachable"]
        <= budgeted
        <= counters["raw_reachable"],
        "Reachability ordering violated",
    )
    stage = STAGES[
        (
            3
            if actual
            else (
                2
                if counters["selected_reachable"]
                else 1 if counters["raw_reachable"] else 0
            )
        )
    ]
    counters.update(
        {
            "rows": 1,
            "actual_exact": actual,
            "raw_reachable_at_applied_budget": budgeted,
            "false_changes_on_initially_exact": original == target and not actual,
            "actual_repairs": original != target and actual,
            "actual_repairs_at_multiple_raw_candidates": original != target
            and actual
            and len(raw) > 1,
            "actual_repairs_at_multiple_selected_candidates": original != target
            and actual
            and len(selected) > 1,
            stage: 1,
        }
    )
    ablations = {}
    for name, output in outputs.items():
        counters[f"{name}_unchanged_output"] = output == original
        counters[f"{name}_exact_gains"] = original != target and output == target
        counters[f"{name}_exact_losses"] = original == target and output != target
        ablations[name] = output == target
        if name != "boundary":
            counters[f"{name}_exact"] = output == target
    return counters, diagnostics, ablations, stage


def group_counts(groups, fields):
    """Count groups by selected row counts without emitting source identifiers."""
    histogram = Counter(
        tuple(group[field] for field in fields) for group in groups.values()
    )
    return [
        {**dict(zip(fields, counts, strict=True)), "source_files": frequency}
        for counts, frequency in sorted(histogram.items())
    ]


def calculate(rows, trace, prior_trace):
    require(
        type(trace) is dict
        and set(trace) == {"version", "rows"}
        and type(trace["version"]) is int
        and trace["version"] == 1
        and type(trace["rows"]) is list
        and len(trace["rows"]) == len(rows),
        "Malformed trace or incomplete row set",
    )
    require(
        type(prior_trace) is dict
        and type(prior_trace.get("version")) is int
        and prior_trace["version"] == 1
        and type(prior_trace.get("rows")) is list
        and len(prior_trace["rows"]) == len(rows),
        "Malformed or incomplete prior trace",
    )
    scopes = ("all", "initially_wrong", "initially_right")
    totals = {
        side: {scope: Counter(dict.fromkeys(STAGES, 0)) for scope in scopes}
        for side in SIDES
    }
    units = {side: {scope: defaultdict(Counter) for scope in scopes} for side in SIDES}
    per_source = {scope: defaultdict(Counter) for scope in scopes}
    both = {scope: Counter() for scope in scopes}
    comparisons = {scope: Counter() for scope in scopes}
    for index, ((corrupt, target, source), witness, prior) in enumerate(
        zip(rows, trace["rows"], prior_trace["rows"], strict=True)
    ):
        require(
            type(witness) is dict
            and set(witness) == {"index", "source", *SIDES}
            and type(witness["index"]) is int
            and witness["index"] == index
            and witness["source"] == source,
            f"Candidate trace row identity differs at row {index}",
        )
        require(
            type(prior) is dict
            and type(prior.get("index")) is int
            and prior["index"] == index
            and prior.get("source") == source,
            f"Prior trace row identity differs at row {index}",
        )
        require(
            corrupt.replace(" ", "") == target.replace(" ", ""),
            f"Row non-space sequence differs at row {index}",
        )
        outputs = {}
        for side, original in (("corrupt", corrupt), ("clean", target)):
            try:
                counts, diagnostics, ablations, stage = verify_side(
                    original, target, witness[side], prior.get(side)
                )
            except ValueError as error:
                raise ValueError(f"Row {index}, {side}: {error}") from None
            outputs[side] = counts
            scope = "initially_right" if original == target else "initially_wrong"
            for label in ("all", scope):
                totals[side][label].update(counts)
                for pool, metric in diagnostics.items():
                    units[side][label][pool].update(metric)
                    for key in (
                        "absent_operation_gaps",
                        "multi_space_magnitude_gaps",
                        "additional_units_lost_to_conflicts",
                    ):
                        units[side][label][pool][f"rows_with_{key}"] += metric[key] > 0
                if side == "corrupt":
                    per_source[label][source].update(counts)
                    comparisons[label]["both_exact"] += (
                        ablations["joins"] and ablations["splits"]
                    )
                    comparisons[label]["only_joins_exact"] += (
                        ablations["joins"] and not ablations["splits"]
                    )
                    comparisons[label]["only_splits_exact"] += (
                        ablations["splits"] and not ablations["joins"]
                    )
                    comparisons[label]["neither_exact"] += not (
                        ablations["joins"] or ablations["splits"]
                    )
        scope = "initially_right" if corrupt == target else "initially_wrong"
        for label in ("all", scope):
            both[label]["rows"] += 1
            for key in (
                "raw_reachable",
                "selected_reachable",
                "raw_reachable_at_applied_budget",
                "actual_exact",
            ):
                both[label][key] += outputs["corrupt"][key] and outputs["clean"][key]

    wrong = totals["corrupt"]["initially_wrong"]
    require(
        sum(wrong[key] for key in STAGES) == wrong["rows"],
        "Primary row partition differs",
    )
    source_fields = (
        "rows",
        *STAGES,
        "raw_reachable_at_applied_budget",
        "joins_exact_gains",
        "joins_exact_losses",
        "splits_exact_gains",
        "splits_exact_losses",
    )
    for strata in totals.values():
        for counts in strata.values():
            counts["raw_headroom_over_actual"] = (
                counts["raw_reachable"] - counts["actual_exact"]
            )
            counts["selected_headroom_over_actual"] = (
                counts["selected_reachable"] - counts["actual_exact"]
            )
            counts["matched_budget_headroom_over_actual"] = (
                counts["raw_reachable_at_applied_budget"] - counts["actual_exact"]
            )
    return {
        "rows": len(rows),
        "source_files": len(per_source["all"]),
        "counts_by_input_side": totals,
        "operation_coverage_by_input_side": units,
        "both_input_sides": both,
        "corrupt_join_split_comparison": comparisons,
        "corrupt_source_outcome_histograms": {
            scope: group_counts(groups, source_fields)
            for scope, groups in per_source.items()
        },
        "primary_prediction": {
            "unreachable_raw": wrong["unreachable_raw"],
            "lost_at_arbitration_or_application": wrong["lost_at_arbitration"]
            + wrong["lost_at_application"],
            "holds": wrong["unreachable_raw"]
            > wrong["lost_at_arbitration"] + wrong["lost_at_application"],
        },
        "literal_subsets_max_distinct_proposals": LIMIT,
    }


def trace_payload(trace):
    require(
        type(trace) is dict
        and set(trace) == {"version", "rows", *TRACE_METADATA}
        and all(trace[key] == value for key, value in TRACE_METADATA.items()),
        "Candidate trace metadata differs from the frozen inputs",
    )
    return {key: trace[key] for key in ("version", "rows")}


def self_test():
    # Each tuple supplies the strings, raw and selected spans, and the
    # expected (raw, selected, matched-budget, actual) decisions.
    plants = [
        (
            "abcd",
            "abcd",
            [[0, 4, "ab cd"]],
            [[0, 4, "ab cd"]],
            (True, True, True, False),
        ),
        ("abcdef", "ab cdef", [], [], (False, False, False, False)),
        ("abcdef", "ab cdef", [[0, 6, "abc def"]], [], (False, False, False, False)),
        (
            "abcdefgh",
            "ab cd efgh",
            [[0, 8, "ab cdefgh"], [0, 8, "abcd efgh"]],
            [],
            (False, False, False, False),
        ),
        (
            "abcdefgh",
            "ab cd efgh",
            [[0, 4, "ab cd"], [4, 8, "e fgh"]],
            [],
            (False, False, False, False),
        ),
        (
            "abcdefgh",
            "ab cdef gh",
            [[0, 4, "ab cd"], [4, 8, "ef gh"]],
            [[0, 4, "ab cd"], [4, 8, "ef gh"]],
            (True, True, True, True),
        ),
        (
            "abcd",
            "ab  cd",
            [[0, 4, "ab cd"], [0, 4, "ab cd"]],
            [],
            (False, False, False, False),
        ),
        (
            "abcdef",
            "abc def",
            [[0, 6, "ab cdef"], [0, 6, "abc def"]],
            [],
            (True, False, False, False),
        ),
        (
            "abcdefgh",
            "ab cdefgh",
            [[0, 4, "ab cd"], [4, 8, "ef gh"]],
            [[0, 4, "ab cd"], [4, 8, "ef gh"]],
            (True, True, True, False),
        ),
        (
            "éa bcd",
            "éab cd",
            [[0, 4, "éab"], [3, 6, "b cd"]],
            [[0, 4, "éab"]],
            (False, False, False, False),
        ),
        (
            "aa bbcdef",
            "aabb cdef",
            [[0, 5, "aabb"], [3, 9, "bb cdef"]],
            [],
            (False, False, False, False),
        ),
        (
            "aa bbccdd",
            "aabbc cdd",
            [[0, 5, "aabb"], [3, 9, "bbc cdd"]],
            [],
            (False, False, False, False),
        ),
        (
            "abcdefghi",
            "abc defghi",
            [[0, 6, "abc def"], [6, 9, "g hi"]],
            [[6, 9, "g hi"]],
            (True, False, True, False),
        ),
    ]
    positive = dict(
        raw=[],
        selected=[],
        raw_exact=True,
        selected_exact=True,
        boundary="",
        joins="",
        splits="",
    )
    rows = []
    trace = {"version": 1, "rows": []}
    prior = {"version": 1, "rows": []}

    def fixture_apply(original, edits):
        # A literal reverse string splice, independent of the verifier replay.
        for start, end, replacement in reversed(edits):
            original = original[:start] + replacement + original[end:]
        return original

    for index, (original, target, raw, selected, expected) in enumerate(plants):
        source = f"planted-source-{index // 2}"
        rows.append((original, target, source))
        boundary = fixture_apply(original, selected)
        joins = fixture_apply(
            original, [edit for edit in selected if " " not in edit[2]]
        )
        splits = fixture_apply(original, [edit for edit in selected if " " in edit[2]])
        corrupt = dict(
            raw=raw,
            selected=selected,
            raw_exact=expected[0],
            selected_exact=expected[1],
            boundary=boundary,
            joins=joins,
            splits=splits,
        )
        clean = positive | dict(boundary=target, joins=target, splits=target)
        old_corrupt = dict(
            input=original, noop=original, edits=selected, boundary=boundary
        )
        old_clean = dict(input=target, noop=target, edits=[], boundary=target)
        trace["rows"].append(
            dict(index=index, source=source, corrupt=corrupt, clean=clean)
        )
        prior["rows"].append(
            dict(index=index, source=source, corrupt=old_corrupt, clean=old_clean)
        )

    verified = calculate(
        rows,
        trace_payload(parse_json(json.dumps(trace | TRACE_METADATA))),
        parse_json(json.dumps(prior)),
    )
    wrong = verified["counts_by_input_side"]["corrupt"]["initially_wrong"]
    actual = dict(
        zip(
            (
                "raw_reachable",
                "selected_reachable",
                "raw_reachable_at_applied_budget",
                "actual_exact",
            ),
            map(sum, zip(*(plant[-1] for plant in plants[1:]), strict=True)),
            strict=True,
        )
    )
    require(
        all(wrong[key] == value for key, value in actual.items()),
        "Planted aggregate differs",
    )
    require(
        wrong["raw_literal_crosschecks"] == len(plants) - 1,
        "Literal checks skipped on plants",
    )
    require(
        verified["counts_by_input_side"]["corrupt"]["initially_right"][
            "false_changes_on_initially_exact"
        ]
        == 1,
        "Initially exact false change was missed",
    )
    metrics = verified["operation_coverage_by_input_side"]["corrupt"][
        "initially_wrong"
    ]["raw"]
    require(
        metrics["rows_with_absent_operation_gaps"] == 3
        and metrics["rows_with_multi_space_magnitude_gaps"] == 1
        and metrics["rows_with_additional_units_lost_to_conflicts"] == 4,
        "Planted gap failure diagnostics differ",
    )
    require(
        "planted-source" not in json.dumps(verified),
        "Public report leaks source identifiers",
    )

    changes = [
        (1, "raw_exact", True, "Claimed oracle flag differs"),
        (5, "selected_exact", False, "Claimed oracle flag differs"),
        (5, "raw", [], "Selected proposals missing from raw pool"),
        (5, "joins", "ab cdef gh", "Literal boundary, joins or splits replay differs"),
        (
            5,
            "selected",
            [[0, 5, "ab cde"]],
            "Selected edits or boundary differs from prior",
        ),
        (1, "raw", [[0, 6, " abcdef"]], "Proposal gap must be interior"),
        (1, "raw", [[0, 6, "ab  cdef"]], "change one ASCII space"),
        (1, "raw", [[0, 6, "Ab cdef"]], "retain the non-space sequence"),
    ]
    for index, field, value, message in changes:
        wrong_trace = deepcopy(trace)
        wrong_trace["rows"][index]["corrupt"][field] = value
        try:
            calculate(rows, wrong_trace, prior)
        except ValueError as error:
            require(
                message in str(error), f"Wrong control failure for {field}: {error}"
            )
        else:
            raise ValueError(f"Invalid witness accepted for {field}")
    try:
        trace_payload(trace | TRACE_METADATA | {"prior_trace_sha256": "wrong"})
    except ValueError as error:
        require(
            "Candidate trace metadata differs" in str(error), "Wrong provenance failure"
        )
    else:
        raise ValueError("Corrupt provenance was accepted")
    print(
        f"Verified {len(plants)} planted rows and rejected "
        f"{len(changes) + 1} corrupted witnesses"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    for name in ("acl-dir", "prior-trace", "trace", "output"):
        parser.add_argument("--" + name, type=Path)
    args = parser.parse_args()
    paths = (args.acl_dir, args.prior_trace, args.trace, args.output)
    if args.self_test:
        if any(paths):
            parser.error("--self-test takes no input or output paths")
        self_test()
        return
    if not all(paths):
        parser.error("--acl-dir, --prior-trace, --trace and --output are required")

    try:
        reservation = RESERVATION.read_bytes()
        require(
            lf_sha(reservation) == RESERVATION_SHA, "ACL reservation digest differs"
        )
        prior = args.prior_trace.read_bytes()
        require(sha(prior) == PRIOR_SHA, "Frozen prior private trace digest differs")
        rows = acl_rows(args.acl_dir, parse_json(reservation))
        require(
            len(rows) == 500
            and len({row[2] for row in rows}) == 478
            and sum(corrupt != target for corrupt, target, _ in rows) == 203,
            "Reserved ACL denominators differ",
        )
        raw_trace = args.trace.read_bytes()
        report = calculate(
            rows, trace_payload(parse_json(raw_trace)), parse_json(prior)
        )
        corrupt = report["counts_by_input_side"]["corrupt"]["all"]
        require(
            corrupt["actual_repairs"] == 3
            and corrupt["false_changes_on_initially_exact"] == 10,
            "Prior observed corrupt-side exact transitions differ",
        )
        result = {
            "version": "lexinorm-candidate-ceiling-verified-v1",
            "trace_sha256": sha(raw_trace),
            "prior_trace_sha256": PRIOR_SHA,
            "reservation_sha256_lf": RESERVATION_SHA,
            **EXECUTION_FIELDS,
            **report,
        }
        with args.output.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(result, indent=2, sort_keys=True) + "\n")
    except (KeyError, ValueError, TypeError, OSError) as error:
        parser.exit(2, f"Candidate ceiling verification incomplete: {error}\n")


if __name__ == "__main__":
    main()
