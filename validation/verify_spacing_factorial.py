"""Independently verify and aggregate the ACL spacing factorial traces."""

import argparse
import json
import re
from collections import Counter, defaultdict
from copy import deepcopy
from itertools import combinations
from pathlib import Path

from verify_acl_assessment import (
    RESERVATION,
    RESERVATION_SHA,
    acl_rows,
    lf_sha,
    row_sha,
    sha,
)

ARMS = ("noop", "spelling", "boundary", "combined")
SIDES = ("corrupt", "clean")
PAIRS = tuple(combinations(ARMS, 2))
PRIMARY_PAIR = "boundary_vs_combined"
VERSION = "lexinorm-spacing-factorial-verified-v1"
PRIOR_RESULT = Path(__file__).with_name("lexinorm-acl-software-results.json")
PRIOR_RESULT_SHA = "78f9cd4e4d26b1b8b0b16d68b1dfb505d7a8b57ccf626e21e1863f9af114f124"
PRIOR_TRACE_SHA = "c4b59718cf6769c1674ff834a2dfa013623efe581498cdc3bcf36430bf7a6683"
ENGINE_DIGESTS = {
    "boundary_context.py": "35ad56567206c4e6c55d3b3ec3484dffe7927d51c601340fd0647f6ce271a179",
    "checker.py": "9497538f61690c2c1ff644d669c01d437ad5cccafcf86fbb7b3274a90108b466",
    "lexinorm_context_development.py": "8060bd4bf16e2a4abadb8f66f7350d389e0a424829764588c7fb32bb90ba8502",
}
DICTIONARY_DIGESTS = {
    "improved_bigram_dict.txt": "04d3c4d773f7125847065be3b8308e94278c9c389c74a642c7973d02e447b3ed",
    "improved_symspell_dict.txt": "82b313f28d10abc16d456df0354f55e02692768e287242b469463fa02105cbd4",
    "whitelist.txt": "8409a37d8f81785592e70da1169e2687a1421336fdf79adaf2beae8e5356f70c",
}
EXECUTION_FIELDS = {
    "engine_sha256": ENGINE_DIGESTS,
    "dictionary_sha256": DICTIONARY_DIGESTS,
}
DEVELOPMENT_FIELDS = {
    "acl_reservation_sha256_lf": RESERVATION_SHA,
    "prior_trace_sha256": PRIOR_TRACE_SHA,
}
SIDE_FIELDS = {"input", *ARMS, "edits"}
OUTCOMES = ("both_exact", "gained", "lost", "neither_exact")
EXACTNESS_PAIR = {
    (True, True): "both_exact",
    (True, False): "gained",
    (False, True): "lost",
    (False, False): "neither_exact",
}


def nonspace(text):
    return text.replace(" ", "")


def gap_counts(text):
    """Map each ASCII space run to its offset among non-space codepoints."""
    counts = Counter()
    previous_spaces = 0
    for run in re.finditer(" +", text):
        width = run.end() - run.start()
        counts[run.start() - previous_spaces] = width
        previous_spaces += width
    return counts


def error_counts(observed, reference):
    return reference - observed, observed - reference


def reconstruct(original, edits):
    """Apply ordered, nonoverlapping ranges into the original Unicode string."""
    if type(edits) is not list:
        raise ValueError("Boundary edits must be an array")
    cursor = inserted = deleted = 0
    last_start = -1
    pieces = []
    for edit in edits:
        if type(edit) is not list or len(edit) != 3:
            raise ValueError("Malformed boundary edit")
        start, end, replacement = edit
        if (
            type(start) is not int
            or type(end) is not int
            or not cursor <= start <= end <= len(original)
            or type(replacement) is not str
            or start <= last_start
        ):
            raise ValueError("Invalid, unordered, or overlapping boundary range")
        previous = original[start:end]
        if nonspace(previous) != nonspace(replacement) or previous == replacement:
            raise ValueError("Boundary edit must change only ASCII spaces")
        removed, added = error_counts(gap_counts(replacement), gap_counts(previous))
        deleted += removed.total()
        inserted += added.total()
        pieces.extend((original[cursor:start], replacement))
        last_start = start
        cursor = end
    pieces.append(original[cursor:])
    return "".join(pieces), inserted, deleted


def unique_outputs(prior, index, row):
    if (
        type(prior) is not dict
        or type(prior.get("row")) is not int
        or prior["row"] != index
        or prior.get("input_sha256") != row_sha(row)
        or type(prior.get("outputs")) is not dict
    ):
        raise ValueError("Prior trace row identity differs")
    outputs = prior["outputs"].get("unique")
    if (
        type(outputs) is not list
        or len(outputs) != len(SIDES)
        or any(type(value) is not str for value in outputs)
    ):
        raise ValueError("Malformed prior unique outputs")
    return outputs


def score_output(counts, output, original, target, input_errors, target_gaps):
    exact = output == target
    initial_exact = original == target
    counts["exact"] += exact
    counts["same_as_input"] += output == original
    counts["nonspace_changed"] += nonspace(output) != nonspace(original)
    if initial_exact:
        counts["initially_exact_stayed_exact"] += exact
        counts["initially_exact_lost"] += not exact
    else:
        counts["initially_inexact_repaired"] += exact
        counts["initially_inexact_stayed_inexact"] += not exact
    eligible = nonspace(output) == nonspace(target)
    counts["gap_eligible_rows"] += eligible
    if eligible:
        missing, excess = error_counts(gap_counts(output), target_gaps)
        input_missing, input_excess = input_errors
        for label, current, previous in (
            ("missing", missing, input_missing),
            ("excess", excess, input_excess),
        ):
            counts[f"residual_{label}_spaces"] += current.total()
            counts[f"retained_{label}_spaces"] += (current & previous).total()
            counts[f"new_{label}_spaces"] += (current - previous).total()
            counts[f"resolved_{label}_spaces"] += (previous - current).total()
    return exact


def empty_totals():
    fields = [
        "exact",
        "same_as_input",
        "nonspace_changed",
        "initially_exact_stayed_exact",
        "initially_exact_lost",
        "initially_inexact_repaired",
        "initially_inexact_stayed_inexact",
        "gap_eligible_rows",
    ]
    fields.extend(
        f"{kind}_{direction}_spaces"
        for kind in ("residual", "retained", "new", "resolved")
        for direction in ("missing", "excess")
    )
    return Counter(dict.fromkeys(fields, 0))


def pair_summary(grouped, strata, different_rows):
    counts = dict.fromkeys(OUTCOMES, 0)
    histogram = Counter()
    gained_sources = lost_sources = 0
    for group in grouped.values():
        for name in OUTCOMES:
            counts[name] += group[name]
        gains, losses = group["gained"], group["lost"]
        histogram[gains, losses] += 1
        gained_sources += gains > 0
        lost_sources += losses > 0
    return {
        **counts,
        "different_rows": different_rows,
        "gained_source_files": gained_sources,
        "lost_source_files": lost_sources,
        "by_initial_input": {key: dict(values) for key, values in strata.items()},
        "source_gain_loss_histogram": [
            {"gained": gained, "lost": lost, "source_files": groups}
            for (gained, lost), groups in sorted(histogram.items())
        ],
    }


def calculate(rows, trace, prior_trace=None):
    """Validate private witnesses and score an aligned sequence of input triples.

    Rows are (corrupt, correct, source). The optional prior is the parsed, ordered
    ACL software trace. The CLI verifies its digest before passing it here.
    """
    rows = list(rows)
    if (
        type(trace) is not dict
        or not {"version", "rows"} <= set(trace)
        or type(trace["version"]) is not int
        or trace["version"] != 1
        or type(trace["rows"]) is not list
        or len(rows) != len(trace["rows"])
    ):
        raise ValueError("Malformed factorial trace or incomplete row set")
    metadata = {key: trace[key] for key in trace.keys() - {"version", "rows"}}
    if metadata not in ({}, EXECUTION_FIELDS, EXECUTION_FIELDS | DEVELOPMENT_FIELDS):
        raise ValueError("Factorial trace differs from the frozen execution metadata")
    if prior_trace is not None and (
        type(prior_trace) is not list or len(prior_trace) != len(rows)
    ):
        raise ValueError("Incomplete prior trace")

    totals = {side: {arm: empty_totals() for arm in ARMS} for side in SIDES}
    physical = {
        side: {"inserted_ascii_spaces": 0, "deleted_ascii_spaces": 0} for side in SIDES
    }
    groups = {side: {pair: defaultdict(Counter) for pair in PAIRS} for side in SIDES}
    strata = {
        side: {
            pair: {
                key: Counter(dict.fromkeys(OUTCOMES, 0)) for key in ("exact", "inexact")
            }
            for pair in PAIRS
        }
        for side in SIDES
    }
    different = {side: Counter() for side in SIDES}
    sources = set()
    for index, (row, witness) in enumerate(zip(rows, trace["rows"], strict=True)):
        corrupt, target, source = row
        if (
            any(type(value) is not str for value in row)
            or not source
            or nonspace(corrupt) != nonspace(target)
        ):
            raise ValueError(f"Input/reference alignment differs at row {index}")
        if (
            type(witness) is not dict
            or set(witness) != {"index", "source", *SIDES}
            or type(witness["index"]) is not int
            or witness["index"] != index
            or witness["source"] != source
        ):
            raise ValueError(f"Factorial row identity differs at row {index}")

        sources.add(source)
        target_gaps = gap_counts(target)
        prior = (
            None
            if prior_trace is None
            else unique_outputs(prior_trace[index], index, row)
        )
        for side_index, (side, original) in enumerate(
            zip(SIDES, (corrupt, target), strict=True)
        ):
            values = witness[side]
            if (
                type(values) is not dict
                or set(values) != SIDE_FIELDS
                or any(type(values[field]) is not str for field in ("input", *ARMS))
                or values["input"] != original
                or values["noop"] != original
            ):
                raise ValueError(f"Invalid inputs or outputs at row {index} ({side})")
            if prior is not None and values["combined"] != prior[side_index]:
                raise ValueError(
                    f"Combined differs from prior unique at row {index} ({side})"
                )
            replayed, inserted, deleted = reconstruct(original, values["edits"])
            if replayed != values["boundary"] or nonspace(replayed) != nonspace(
                original
            ):
                raise ValueError(f"Boundary replay differs at row {index} ({side})")
            physical[side]["inserted_ascii_spaces"] += inserted
            physical[side]["deleted_ascii_spaces"] += deleted
            input_errors = error_counts(gap_counts(original), target_gaps)
            exact = {
                arm: score_output(
                    totals[side][arm],
                    values[arm],
                    original,
                    target,
                    input_errors,
                    target_gaps,
                )
                for arm in ARMS
            }
            stratum = "exact" if original == target else "inexact"
            for pair in PAIRS:
                left, right = pair
                label = EXACTNESS_PAIR[exact[left], exact[right]]
                groups[side][pair][source][label] += 1
                strata[side][pair][stratum][label] += 1
                different[side][pair] += values[left] != values[right]

    pairs = {}
    for side in SIDES:
        pairs[side] = {}
        for left, right in PAIRS:
            pair = (left, right)
            summary = pair_summary(
                groups[side][pair], strata[side][pair], different[side][pair]
            )
            if (
                totals[side][left]["exact"] - totals[side][right]["exact"]
                != summary["gained"] - summary["lost"]
            ):
                raise ValueError(
                    "Paired discordance does not match arm exactness totals"
                )
            pairs[side][f"{left}_vs_{right}"] = summary

    return {
        "rows": len(rows),
        "source_files": len(sources),
        "primary_pair": PRIMARY_PAIR,
        "totals": totals,
        "boundary_physical_edits": physical,
        "pairs": pairs,
    }


def strict_object(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("Duplicate fields in JSON witness")
    return result


def load_json(raw):
    return json.loads(raw, object_pairs_hook=strict_object)


def verify_prior_digest(prior_raw, published):
    if published["version"] != "lexinorm-acl-software-verified-v1" or published[
        "assessment"
    ]["trace_sha256"] != sha(prior_raw):
        raise ValueError(
            "Prior private trace differs from the published verifier digest"
        )


def self_test():
    rows = [
        ("a  a a", "a a  a", "shared"),
        ("a a  a", "a a  a", "shared"),
        ("éa", " éa ", "other"),
        ("cc", "c c", "third"),
    ]
    trace = {"version": 1, "rows": []}
    prior = []
    examples = [
        ("b  a a", "a a  a", "a  a a", [[1, 3, " "], [4, 5, "  "]]),
        ("a a  a", "a  a a", "a a  a", [[1, 2, "  "], [3, 5, " "]]),
        ("éa", " éa ", " éa ", [[0, 0, " "], [2, 2, " "]]),
        ("cc", "cc", "zz", []),
    ]
    for index, (row, example) in enumerate(zip(rows, examples, strict=True)):
        original, target, source = row
        spelling, boundary, combined, edits = example
        clean_combined = "a aa" if index == 0 else target
        trace["rows"].append(
            {
                "index": index,
                "source": source,
                "corrupt": dict(
                    input=original,
                    noop=original,
                    spelling=spelling,
                    boundary=boundary,
                    combined=combined,
                    edits=edits,
                ),
                "clean": dict(
                    input=target,
                    noop=target,
                    spelling=target,
                    boundary=target,
                    combined=clean_combined,
                    edits=[],
                ),
            }
        )
        prior.append(
            {
                "row": index,
                "input_sha256": row_sha(row),
                "outputs": {"unique": [combined, clean_combined]},
            }
        )
    trace = load_json(json.dumps(trace))
    prior_raw = json.dumps(prior).encode()
    published = {
        "version": "lexinorm-acl-software-verified-v1",
        "assessment": {"trace_sha256": sha(prior_raw)},
    }
    verify_prior_digest(prior_raw, published)
    totals = calculate(rows, trace, load_json(prior_raw))
    paired = totals["pairs"]["corrupt"][PRIMARY_PAIR]
    expected_boundary = {
        "exact": 2,
        "initially_exact_lost": 1,
        "initially_inexact_repaired": 2,
        "gap_eligible_rows": 4,
        "residual_missing_spaces": 2,
        "residual_excess_spaces": 1,
        "retained_missing_spaces": 1,
        "retained_excess_spaces": 0,
        "new_missing_spaces": 1,
        "new_excess_spaces": 1,
        "resolved_missing_spaces": 3,
        "resolved_excess_spaces": 1,
    }
    checks = (
        totals["rows"] == 4,
        totals["source_files"] == 3,
        all(
            paired[field] == 1
            for field in (*OUTCOMES, "gained_source_files", "lost_source_files")
        ),
        paired["by_initial_input"]["exact"]["lost"] == 1,
        paired["by_initial_input"]["inexact"]["gained"] == 1,
        paired["source_gain_loss_histogram"]
        == [
            {"gained": 0, "lost": 0, "source_files": 2},
            {"gained": 1, "lost": 1, "source_files": 1},
        ],
        all(
            totals["totals"]["corrupt"]["boundary"][key] == value
            for key, value in expected_boundary.items()
        ),
        totals["totals"]["corrupt"]["spelling"]["nonspace_changed"] == 1,
        totals["totals"]["corrupt"]["combined"]["gap_eligible_rows"] == 3,
        totals["totals"]["clean"]["combined"]["initially_exact_lost"] == 1,
        totals["pairs"]["clean"][PRIMARY_PAIR]["gained"] == 1,
        totals["boundary_physical_edits"]["corrupt"]
        == {
            "inserted_ascii_spaces": 4,
            "deleted_ascii_spaces": 2,
        },
        all(json.dumps(row[2]) not in json.dumps(totals) for row in rows),
        totals == calculate(rows, trace),
        totals == calculate(rows, trace | EXECUTION_FIELDS),
        totals == calculate(rows, trace | EXECUTION_FIELDS | DEVELOPMENT_FIELDS, prior),
    )
    if not all(checks):
        failed = [i for i, ok in enumerate(checks) if not ok]
        raise ValueError(f"Planted scoring checks failed: {failed}")

    def reject(operation, reason):
        try:
            operation()
        except ValueError as error:
            if reason in str(error):
                return
            raise
        raise ValueError(f"Negative control was accepted: {reason}")

    reject(
        lambda: verify_prior_digest(prior_raw + b" ", published),
        "published verifier digest",
    )
    reject(lambda: load_json('{"version": 1, "version": 1}'), "Duplicate fields")
    wrong = deepcopy(trace)
    wrong["rows"][0]["corrupt"]["boundary"] = "a  a a"
    reject(lambda: calculate(rows, wrong, prior), "Boundary replay differs")
    wrong = deepcopy(trace)
    wrong["rows"][0]["corrupt"]["edits"] = [[1, 3, " "], [2, 3, ""]]
    reject(lambda: calculate(rows, wrong, prior), "overlapping boundary range")
    wrong = deepcopy(trace)
    wrong["rows"][0]["corrupt"]["edits"] = [[1, 3, "\t"]]
    reject(lambda: calculate(rows, wrong, prior), "only ASCII spaces")
    wrong = deepcopy(trace)
    wrong["rows"][0]["clean"]["combined"] = rows[0][1]
    reject(lambda: calculate(rows, wrong, prior), "Combined differs from prior unique")
    wrong = deepcopy(trace)
    wrong["rows"][0]["source"] = "other"
    reject(lambda: calculate(rows, wrong, prior), "Factorial row identity differs")
    wrong["rows"] = list(reversed(trace["rows"]))
    reject(lambda: calculate(rows, wrong, prior), "Factorial row identity differs")
    wrong = deepcopy(trace)
    wrong["rows"][2]["clean"]["input"] = "éa"
    reject(lambda: calculate(rows, wrong, prior), "Invalid inputs or outputs")
    reject(
        lambda: calculate(rows, trace, prior[1:] + prior[:1]),
        "Prior trace row identity differs",
    )
    wrong = deepcopy(trace)
    wrong["rows"][0]["clean"]["edits"] = [[False, 0, " "]]
    reject(lambda: calculate(rows, wrong, prior), "Invalid, unordered")
    wrong = deepcopy(trace)
    del wrong["rows"][0]["clean"]["spelling"]
    reject(lambda: calculate(rows, wrong, prior), "Invalid inputs or outputs")
    wrong = trace | EXECUTION_FIELDS | {"dictionary_sha256": {"extra": "0" * 64}}
    reject(lambda: calculate(rows, wrong), "frozen execution metadata")
    print(
        "Scoring controls passed on 4 planted rows, 3 source groups, "
        "and 13 rejected corruptions"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    for arg in ("acl-dir", "trace", "prior-trace", "output"):
        parser.add_argument("--" + arg, type=Path)
    args = parser.parse_args()
    paths = (args.acl_dir, args.trace, args.prior_trace, args.output)
    if args.self_test:
        if any(paths):
            parser.error("--self-test takes no input or output paths")
        self_test()
        return
    if not all(paths):
        parser.error("--acl-dir, --trace, --prior-trace and --output are required")

    try:
        reservation_raw = RESERVATION.read_bytes()
        if lf_sha(reservation_raw) != RESERVATION_SHA:
            raise ValueError("ACL reservation differs from its frozen digest")
        published_raw = PRIOR_RESULT.read_bytes()
        if lf_sha(published_raw) != PRIOR_RESULT_SHA:
            raise ValueError("Prior public verifier differs from its frozen digest")
        prior_raw = args.prior_trace.read_bytes()
        verify_prior_digest(prior_raw, load_json(published_raw))
        rows = acl_rows(args.acl_dir, load_json(reservation_raw))
        if len(rows) != 500 or len({row[2] for row in rows}) != 478:
            raise ValueError("ACL denominators differ from the development reservation")
        trace_raw = args.trace.read_bytes()
        trace = load_json(trace_raw)
        if any(
            trace.get(key) != expected
            for key, expected in (EXECUTION_FIELDS | DEVELOPMENT_FIELDS).items()
        ):
            raise ValueError("Development trace is missing valid frozen metadata")
        scores = calculate(rows, trace, load_json(prior_raw))
        report = {
            "version": VERSION,
            "trace_sha256": sha(trace_raw),
            "prior_trace_sha256": sha(prior_raw),
            "prior_public_verifier_sha256_lf": PRIOR_RESULT_SHA,
            "reservation_sha256_lf": RESERVATION_SHA,
            "combined_equals_prior_unique": True,
            **EXECUTION_FIELDS,
            **scores,
        }
        with args.output.open("x", encoding="utf-8", newline="\n") as output:
            output.write(json.dumps(report, indent=2, sort_keys=True) + "\n")
    except (KeyError, ValueError, TypeError, OSError) as error:
        parser.exit(2, f"Spacing factorial verification incomplete: {error}\n")


if __name__ == "__main__":
    main()
