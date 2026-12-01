"""Verify fixed-budget ranked gaps and replay the ACL development outputs."""

import argparse
import json
from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from verify_acl_assessment import RESERVATION, RESERVATION_SHA, acl_rows, lf_sha, sha

PRIOR_SHA = "d699dccd785ad5bbbf5a1175bbbc89823e5308cb9bb7a5f04cb9f531ac94e414"
CORPUS_SHA = "db389a911b011aa82fb194352965226a14548310c1a028f6041b1619c7f2dc65"
SIDES = ("corrupt", "clean")
ARMS = ("per_line", "pooled", "threshold")
MINIMUM_ODDS = 19


def require(condition, message):
    if not condition:
        raise ValueError(message)


def parse_json(raw):
    def unique(items):
        result = dict(items)
        require(len(result) == len(items), "Duplicate JSON field")
        return result

    return json.loads(raw, object_pairs_hook=unique)


@dataclass(frozen=True)
class Gap:
    row: int
    offset: int
    gap_index: int
    present: bool
    radius: int
    open_count: int
    closed_count: int

    @property
    def odds(self):
        same, opposite = self.open_count, self.closed_count
        if not self.present:
            same, opposite = opposite, same
        return Fraction(opposite + 1, same + 1)

    @property
    def rank(self):
        return (
            -self.odds,
            -(self.open_count + self.closed_count),
            -self.radius,
            self.row,
            self.offset,
        )

    @property
    def passes(self):
        return self.radius > 0 and self.odds >= MINIMUM_ODDS


def read_gaps(index, original, witness):
    require(
        type(witness) is dict and set(witness) == {"gaps", "protected", "outputs"},
        "Malformed gap witness",
    )
    spans = witness["protected"]
    require(type(spans) is list, "Malformed protected spans")
    covered = set()
    for span in spans:
        require(
            type(span) is list
            and len(span) == 2
            and all(type(value) is int for value in span)
            and 0 <= span[0] < span[1] <= len(original),
            "Invalid protected span",
        )
        covered.update(range(*span))

    nonspaces = [(i, char) for i, char in enumerate(original) if char != " "]
    expected = []
    for gap_index, ((left, a), (right, b)) in enumerate(
        zip(nonspaces, nonspaces[1:]), start=1
    ):
        if (
            right - left in (1, 2)
            and a.isascii()
            and a.isalpha()
            and b.isascii()
            and b.isalpha()
            and covered.isdisjoint(range(left, right + 1))
        ):
            expected.append((left + 1, right - left == 2, gap_index))

    records = witness["gaps"]
    require(
        type(records) is list and len(records) == len(expected),
        "Gap list length differs from eligible coordinates",
    )
    result = []
    for record, (offset, present, gap_index) in zip(records, expected, strict=True):
        require(type(record) is list and len(record) == 5, "Malformed gap record")
        seen_offset, seen_present, radius, opened, closed = record
        require(
            type(seen_offset) is int
            and seen_offset == offset
            and seen_present is present,
            "Gap coordinates or direction differ from eligibility",
        )
        require(
            all(type(value) is int and value >= 0 for value in (radius, opened, closed))
            and (radius == 0) == (opened + closed == 0),
            "Invalid support record",
        )
        result.append(Gap(index, offset, gap_index, present, radius, opened, closed))
    return result


def widths(text):
    """Record ASCII-space widths before, between, and after non-space characters."""
    result = [0]
    for character in text:
        if character == " ":
            result[-1] += 1
        else:
            result.append(0)
    return result


def stream(text):
    return text.replace(" ", "")


def replay(original, gaps):
    chunks = []
    cursor = 0
    for gap in sorted(gaps, key=lambda item: item.offset):
        chunks.append(original[cursor : gap.offset])
        if not gap.present:
            chunks.append(" ")
        cursor = gap.offset + gap.present
    chunks.append(original[cursor:])
    return "".join(chunks)


def required_edits(before, target):
    return {
        index: after - old
        for index, (old, after) in enumerate(zip(before, target, strict=True))
        if after != old
    }


def attainable(required, pool):
    # Every pool edit toggles one distinct gap. Exactness requires the whole
    # signed difference, including any unsupported endpoints or larger magnitudes.
    available = {(gap.gap_index, -1 if gap.present else 1) for gap in pool}
    return all(item in available for item in required.items())


def transitions(after, before):
    return {
        "gains": int(after and not before),
        "losses": int(before and not after),
    }


def gap_changes(before, after, target):
    counts = Counter(
        resolved_gaps=0,
        introduced_gaps=0,
        missing_gap_units=0,
        excess_gap_units=0,
    )
    for old, new, gold in zip(before, after, target, strict=True):
        counts["resolved_gaps"] += old != gold and new == gold
        counts["introduced_gaps"] += old == gold and new != gold
        counts["missing_gap_units"] += max(0, gold - new)
        counts["excess_gap_units"] += max(0, new - gold)
    return counts


def side_summary(rows, records, historical, side):
    lines = []
    for index, ((corrupt, target, source), record, prior) in enumerate(
        zip(rows, records, historical, strict=True)
    ):
        original = corrupt if side == "corrupt" else target
        witness = record[side]
        old = prior[side]
        require(
            type(old) is dict
            and type(old.get("raw")) is list
            and type(old.get("raw_exact")) is bool
            and type(old.get("boundary")) is str
            and stream(old["boundary"]) == stream(target),
            f"Malformed historical evidence at row {index} ({side})",
        )
        try:
            gaps = read_gaps(index, original, witness)
        except ValueError as error:
            raise ValueError(f"Row {index} ({side}): {error}") from None
        outputs = witness["outputs"]
        require(
            type(outputs) is dict
            and set(outputs) == set(ARMS)
            and all(type(output) is str for output in outputs.values()),
            f"Malformed outputs at row {index} ({side})",
        )
        lines.append((original, target, source, gaps, outputs, old))

    slots = sum(len(old["raw"]) for _, _, _, _, _, old in lines)
    eligible = [gap for _, _, _, gaps, _, _ in lines for gap in gaps]
    pooled_ranked, pooled_position = defaultdict(list), defaultdict(list)
    for gap in sorted(eligible, key=lambda item: item.rank)[:slots]:
        pooled_ranked[gap.row].append(gap)
    for gap in eligible[:slots]:
        pooled_position[gap.row].append(gap)

    state = Counter(initially_right=0, initially_wrong=0)
    old_counts = Counter(wrong_reachable=0, exact=0, unchanged_output=0)
    old_vs_unchanged = Counter(gains=0, losses=0)
    old_gaps, unchanged_gaps = Counter(), Counter()
    arms = {arm: defaultdict(Counter) for arm in ARMS}
    source_counts = {arm: defaultdict(Counter) for arm in ARMS}
    for index, (original, target, source, gaps, outputs, old) in enumerate(lines):
        cap = len(old["raw"])
        wrong = original != target
        old_actual = old["boundary"] == target
        require(
            old["raw_exact"] or (wrong and not old_actual),
            "Historical reachability disagrees",
        )
        state["initially_wrong" if wrong else "initially_right"] += 1
        old_counts["wrong_reachable"] += wrong and old["raw_exact"]
        old_counts["exact"] += old_actual
        old_counts["unchanged_output"] += old["boundary"] == original
        old_vs_unchanged.update(transitions(old_actual, not wrong))
        before, gold = widths(original), widths(target)
        required = required_edits(before, gold)
        old_gaps.update(gap_changes(before, widths(old["boundary"]), gold))
        unchanged_gaps.update(gap_changes(before, before, gold))
        pools = {
            "per_line": (sorted(gaps, key=lambda item: item.rank)[:cap], gaps[:cap]),
            "pooled": (pooled_ranked[index], pooled_position[index]),
            "threshold": (gaps, None),
        }
        for arm, (pool, position) in pools.items():
            chosen = [gap for gap in pool if gap.passes]
            computed = replay(original, chosen)
            require(
                computed == outputs[arm],
                f"Output replay differs at row {index} ({side}, {arm})",
            )
            reachable = attainable(required, pool)
            actual = computed == target
            require(
                not actual or reachable,
                "Literal replay disagrees with pool attainability",
            )
            counts = arms[arm]
            counts["budget"].update(
                filled=len(pool),
                applied=len(chosen),
                rows_with_filled_slots=bool(pool),
                rows_with_applied_edits=bool(chosen),
            )
            changes = gap_changes(before, widths(computed), gold)
            counts["gap_changes"].update(changes)
            counts["vs_historical_blind"].update(transitions(actual, old_actual))
            counts["vs_unchanged"].update(transitions(actual, not wrong))
            counts["wrong_reachable_vs_historical_raw"].update(
                {
                    key: value * wrong
                    for key, value in transitions(reachable, old["raw_exact"]).items()
                }
            )
            additions = {
                "wrong_reachable": int(wrong and reachable),
                "wrong_reachable_with_applied_edits": int(
                    wrong and attainable(required, chosen)
                ),
                "actual_exact": int(actual),
                "preserved_initially_right": int(not wrong and actual),
                "strict_positive_rows": int(wrong and actual and not old_actual),
                "mixed_rows": int(
                    changes["resolved_gaps"] > 0 and changes["introduced_gaps"] > 0
                ),
            }
            counts["outcomes"].update(additions)
            groups = source_counts[arm][source]
            groups.update(
                rows=1,
                initially_wrong=int(wrong),
                wrong_reachable=additions["wrong_reachable"],
                strict_positive_rows=additions["strict_positive_rows"],
                mixed_rows=additions["mixed_rows"],
                actual_losses_vs_historical=int(old_actual and not actual),
                actual_losses_vs_unchanged=int(not wrong and not actual),
            )
            if position is not None:
                require(
                    arm != "per_line" or len(position) == len(pool),
                    "Position control budget differs",
                )
                position_reachable = attainable(required, position)
                counts["position_control"].update(
                    filled=len(position),
                    wrong_reachable=int(wrong and position_reachable),
                    only_ranked_wrong_reachable=int(
                        wrong and reachable and not position_reachable
                    ),
                    only_position_wrong_reachable=int(
                        wrong and position_reachable and not reachable
                    ),
                )

    for arm, counts in arms.items():
        budget = counts["budget"]
        budget["n_proposed"] = budget["filled"]
        budget["n_applied"] = budget["applied"]
        if arm == "threshold":
            budget["requested"] = None
        else:
            budget["requested"] = slots
            budget["unfilled"] = slots - budget["filled"]
            require(
                counts["position_control"]["filled"] == budget["filled"],
                "Position control total budget differs",
            )
        groups = source_counts[arm]
        fields = tuple(next(iter(groups.values())))
        histogram = Counter(
            tuple(group[field] for field in fields) for group in groups.values()
        )
        counts["source_outcome_histogram"] = [
            {**dict(zip(fields, values, strict=True)), "source_files": frequency}
            for values, frequency in sorted(histogram.items())
        ]
    return {
        "rows": len(rows),
        **state,
        "source_files": len({source for _, _, source in rows}),
        "eligible_gaps": len(eligible),
        "unchanged": {"exact": state["initially_right"], "gap_changes": unchanged_gaps},
        "historical": {
            "raw_candidates": slots,
            **old_counts,
            "vs_unchanged": old_vs_unchanged,
            "gap_changes": old_gaps,
        },
        "arms": arms,
    }


def calculate(rows, trace, prior):
    require(
        type(trace) is dict
        and set(trace) == {"version", "corpus_sha256", "rows"}
        and trace["corpus_sha256"] == CORPUS_SHA
        and type(trace["version"]) is int
        and trace["version"] == 1
        and type(trace["rows"]) is list
        and len(trace["rows"]) == len(rows),
        "Malformed trace, corpus digest, or row count",
    )
    require(
        type(prior) is dict
        and type(prior.get("version")) is int
        and prior["version"] == 1
        and type(prior.get("rows")) is list
        and len(prior["rows"]) == len(rows),
        "Malformed or incomplete prior trace",
    )
    require(bool(rows), "No rows to score")
    for index, ((corrupt, clean, source), record, old) in enumerate(
        zip(rows, trace["rows"], prior["rows"], strict=True)
    ):
        require(
            stream(corrupt) == stream(clean), f"Non-space streams differ at row {index}"
        )
        require(
            type(record) is dict
            and set(record) == {"index", "source", *SIDES}
            and type(old) is dict
            and all(side in old for side in SIDES)
            and all(
                type(row.get("index")) is int
                and row["index"] == index
                and row.get("source") == source
                for row in (record, old)
            ),
            f"Trace row identity differs at row {index}",
        )
    return {
        "sides": {
            side: side_summary(rows, trace["rows"], prior["rows"], side)
            for side in SIDES
        }
    }


def self_test():
    def witness(gaps, per_line, pooled, threshold):
        return {
            "gaps": gaps,
            "protected": [],
            "outputs": dict(zip(ARMS, (per_line, pooled, threshold), strict=True)),
        }

    rows = [
        ("abcd", "ab cd", "source-one"),
        ("wxy z", "w xy z", "source-one"),
        ("mnop", "m no p", "source-two"),
    ]
    candidates = [
        witness(
            [[1, False, 1, 18, 0], [2, False, 1, 18, 0], [3, False, 0, 0, 0]],
            "a bcd",
            "abcd",
            "a b cd",
        ),
        witness(
            [[1, False, 2, 19, 0], [2, False, 0, 0, 0], [3, True, 1, 0, 19]],
            "w xy z",
            "w xyz",
            "w xyz",
        ),
        witness(
            [[1, False, 1, 37, 1], [2, False, 0, 0, 0], [3, False, 1, 56, 2]],
            "m no p",
            "m no p",
            "m no p",
        ),
    ]
    clean_candidates = [
        witness(
            [[1, False, 0, 0, 0], [2, True, 1, 0, 18], [4, False, 0, 0, 0]],
            "ab cd",
            "ab cd",
            "abcd",
        ),
        witness(
            [[1, True, 0, 0, 0], [3, False, 0, 0, 0], [4, True, 0, 0, 0]],
            "w xy z",
            "w xy z",
            "w xy z",
        ),
        witness(
            [[1, True, 0, 0, 0], [3, False, 0, 0, 0], [4, True, 0, 0, 0]],
            "m no p",
            "m no p",
            "m no p",
        ),
    ]
    trace = {"version": 1, "corpus_sha256": CORPUS_SHA, "rows": []}
    prior = {"version": 1, "rows": []}
    for index, ((original, target, source), corrupt, clean, raw_count) in enumerate(
        zip(rows, candidates, clean_candidates, (1, 1, 2), strict=True)
    ):
        identity = {"index": index, "source": source}
        trace["rows"].append({**identity, "corrupt": corrupt, "clean": clean})
        prior["rows"].append(
            {
                **identity,
                "corrupt": {
                    "raw": [None] * raw_count,
                    "raw_exact": index == 0,
                    "boundary": target if index == 0 else original,
                },
                "clean": {"raw": [], "raw_exact": True, "boundary": target},
            }
        )

    report = calculate(rows, trace, prior)["sides"]
    per_line, pooled, threshold = (report["corrupt"]["arms"][arm] for arm in ARMS)
    require(
        per_line["outcomes"]["wrong_reachable"] == 2
        and per_line["outcomes"]["strict_positive_rows"] == 2
        and per_line["position_control"]["wrong_reachable"] == 1
        and per_line["vs_historical_blind"] == {"gains": 2, "losses": 1},
        "Tied ranks, multiple edits, or wrong-position control failed",
    )
    require(
        pooled["outcomes"]["actual_exact"] == 1
        and pooled["outcomes"]["mixed_rows"] == 1
        and pooled["position_control"]["wrong_reachable"] == 2,
        "Pooled selection control failed",
    )
    require(
        threshold["outcomes"]["wrong_reachable"] == 3
        and threshold["gap_changes"]
        == {
            "resolved_gaps": 4,
            "introduced_gaps": 2,
            "missing_gap_units": 1,
            "excess_gap_units": 1,
        }
        and report["clean"]["arms"]["threshold"]["vs_unchanged"]["losses"] == 1,
        "Unrestricted reachability and clean harm control failed",
    )
    # Equal odds with different support, then equal support with different radii.
    rank_control = [
        Gap(0, 1, 1, False, 2, 37, 1),
        Gap(0, 2, 2, False, 1, 18, 0),
        Gap(1, 1, 1, False, 1, 37, 1),
        Gap(0, 3, 3, False, 1, 37, 1),
    ]
    require(
        sorted(rank_control, key=lambda item: item.rank)
        == [rank_control[index] for index in (0, 3, 2, 1)],
        "Exact odds, support, radius, or row order control failed",
    )
    protected = witness([[1, False, 0, 0, 0]], "", "", "")
    protected["protected"] = [[4, 6], [2, 4], [3, 5]]
    require(
        [gap.offset for gap in read_gaps(0, "ab cdé", protected)] == [1],
        "Protected span control failed",
    )
    gaps = read_gaps(0, "abcd", candidates[0])
    for target in ("ab  cd", " abcd", "abcd "):
        require(
            not attainable(required_edits(widths("abcd"), widths(target)), gaps),
            "Ineligible endpoint or multi-unit control failed",
        )

    def expect_failure(modified_rows, modified_trace, reason):
        try:
            calculate(modified_rows, modified_trace, prior)
        except ValueError as error:
            require(reason in str(error), "Unexpected negative control failure")
        else:
            raise ValueError("Negative control did not fail")

    wrong = deepcopy(trace)
    wrong["rows"][0]["corrupt"]["outputs"]["per_line"] = "ab cd"
    expect_failure(rows, wrong, "Output replay differs")
    wrong = deepcopy(trace)
    wrong["rows"][0]["corrupt"]["gaps"].pop()
    expect_failure(rows, wrong, "Gap list length differs")
    wrong = deepcopy(trace)
    wrong["rows"][0]["corrupt"]["gaps"][0][0] = 2
    expect_failure(rows, wrong, "Gap coordinates")
    wrong = deepcopy(trace)
    wrong["rows"][0]["corrupt"]["gaps"][0][2] = 0
    expect_failure(rows, wrong, "Invalid support")
    expect_failure(
        [("abce", *rows[0][1:]), *rows[1:]], trace, "Non-space streams differ"
    )
    return {"synthetic_controls": "PASS"}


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
        print(json.dumps(self_test(), sort_keys=True))
        return
    if not all(paths):
        parser.error("--acl-dir, --prior-trace, --trace and --output are required")

    try:
        reservation = RESERVATION.read_bytes()
        require(
            lf_sha(reservation) == RESERVATION_SHA, "ACL reservation digest differs"
        )
        prior = args.prior_trace.read_bytes()
        require(sha(prior) == PRIOR_SHA, "Frozen historical trace digest differs")
        rows = acl_rows(args.acl_dir, parse_json(reservation))
        require(
            len(rows) == 500
            and len({source for _, _, source in rows}) == 478
            and sum(corrupt != target for corrupt, target, _ in rows) == 203,
            "Reserved ACL denominators differ",
        )
        trace = args.trace.read_bytes()
        scored = calculate(rows, parse_json(trace), parse_json(prior))
        report = {
            "version": "lexinorm-ranked-gaps-verified-v1",
            "scope": "ACL development rows",
            "corpus_sha256": CORPUS_SHA,
            "trace_sha256": sha(trace),
            "prior_trace_sha256": PRIOR_SHA,
            "reservation_sha256_lf": RESERVATION_SHA,
            **scored,
        }
        with args.output.open("x", encoding="utf-8", newline="\n") as output:
            output.write(json.dumps(report, indent=2, sort_keys=True) + "\n")
    except (KeyError, ValueError, TypeError, OSError) as error:
        parser.exit(2, f"Ranked gap verification incomplete: {error}\n")


if __name__ == "__main__":
    main()
