"""Independently score actual software-context outputs on the reserved OCR rows."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESERVATION = HERE / "lexinorm-acl-development-reservation.json"
RESERVATION_SHA = "86c582014b2d0b46cb8d635c9fc4da36606e176000b6c7cc35f788dea4cb4f14"
ARMS = ("unique", "candidate", "term")
SIDES = ("corrupt", "clean")
FILES = ("corrupt.txt", "correct.txt", "source_files.txt", "spelling.txt")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def lf_sha(raw):
    return sha(raw.replace(b"\r\n", b"\n"))


def acl_rows(directory, manifest):
    if set(manifest["files"]) != set(FILES):
        raise ValueError("Unexpected ACL inputs in the reservation")
    columns = {}
    for filename in FILES:
        raw = (directory / filename).read_bytes()
        meta = manifest["files"][filename]
        blob = b"blob " + str(len(raw)).encode() + b"\0" + raw
        if (
            sha(raw) != meta["sha256"]
            or len(raw) != meta["bytes"]
            or hashlib.sha1(blob).hexdigest() != meta["git_blob_sha1"]
            or not raw.endswith(b"\n")
            or b"\r" in raw
        ):
            raise ValueError(f"ACL file differs from its reservation: {filename}")
        lines = raw.decode("utf-8").splitlines()
        if len(lines) != meta["physical_rows"] or not all(lines):
            raise ValueError(f"Missing or blank ACL row: {filename}")
        columns[filename] = lines
    rows = list(zip(*(columns[name] for name in FILES[:3]), strict=True))
    groups = Counter(columns["source_files.txt"])
    reserved_groups = manifest["source_groups"]
    counts = {
        "rows": len(rows),
        "distinct_source_file_uris": len(groups),
        "largest_rows_per_source_file": max(groups.values()),
        "minimum_rows_per_source_file": min(groups.values()),
        "number_of_repeated_source_files": sum(n > 1 for n in groups.values()),
        "rows_from_repeated_source_files": sum(n for n in groups.values() if n > 1),
    }
    if any(reserved_groups[key] != n for key, n in counts.items()) or any(
        corrupt.replace(" ", "") != clean.replace(" ", "") for corrupt, clean, _ in rows
    ):
        raise ValueError("ACL source grouping or spacing reference differs")
    return rows


def row_sha(row):
    return sha(json.dumps(row, ensure_ascii=False, separators=(",", ":")).encode())


def gaps(text):
    """Return the number of ASCII spaces at each offset in the non-space string."""
    offset = 0
    counts = Counter()
    for char in text:
        if char == " ":
            counts[offset] += 1
        else:
            offset += 1
    return counts


def spacing_errors(output, clean_gaps):
    observed = gaps(output)
    return sum(
        abs(observed[key] - clean_gaps[key])
        for key in observed.keys() | clean_gaps.keys()
    )


def paired_scores(rows, texts, unique):
    group_changes = set()
    different = gains = losses = 0
    spacing = dict.fromkeys(
        (
            "eligible_rows",
            "closer_rows",
            "further_rows",
            "tied_rows",
            "unique_space_errors",
            "arm_space_errors",
        ),
        0,
    )
    for (_, clean, source), output, baseline in zip(rows, texts, unique, strict=True):
        if output != baseline:
            different += 1
            group_changes.add(source)
        gains += output == clean and baseline != clean
        losses += baseline == clean and output != clean
        if (
            output.replace(" ", "")
            == baseline.replace(" ", "")
            == clean.replace(" ", "")
        ):
            clean_gaps = gaps(clean)
            arm_error = spacing_errors(output, clean_gaps)
            unique_error = spacing_errors(baseline, clean_gaps)
            spacing["eligible_rows"] += 1
            spacing["closer_rows"] += arm_error < unique_error
            spacing["further_rows"] += arm_error > unique_error
            spacing["tied_rows"] += arm_error == unique_error
            spacing["unique_space_errors"] += unique_error
            spacing["arm_space_errors"] += arm_error
    return different, gains, losses, len(group_changes), spacing


def calculate(rows, trace):
    if len(rows) != len(trace):
        raise ValueError("Missing ACL output rows")
    output_by_arm = {arm: [[], []] for arm in ("unchanged", *ARMS)}
    for index, (inputs, witness) in enumerate(zip(rows, trace, strict=True)):
        outputs = witness["outputs"]
        if (
            type(witness["row"]) is not int
            or witness["row"] != index
            or witness["input_sha256"] != row_sha(inputs)
            or set(outputs) != set(ARMS)
        ):
            raise ValueError("ACL trace row identity or arms disagree")
        for arm, values in {"unchanged": list(inputs[:2]), **outputs}.items():
            if (
                not isinstance(values, list)
                or len(values) != 2
                or any(not isinstance(v, str) for v in values)
            ):
                raise ValueError("Malformed ACL output text")
            for side, value in enumerate(values):
                output_by_arm[arm][side].append(value)

    targets = [row[1] for row in rows]
    target_nonspace = [text.replace(" ", "") for text in targets]
    totals = {}
    for arm, (corrupt, clean) in output_by_arm.items():
        totals[arm] = {
            "typo_exact": sum(out == target for out, target in zip(corrupt, targets)),
            "clean_changed": sum(out != target for out, target in zip(clean, targets)),
            "typo_nonspace_changed": sum(
                out.replace(" ", "") != target
                for out, target in zip(corrupt, target_nonspace)
            ),
            "clean_nonspace_changed": sum(
                out.replace(" ", "") != target
                for out, target in zip(clean, target_nonspace)
            ),
        }

    paired = {}
    for arm in ("candidate", "term"):
        paired[arm] = {"spacing": {}}
        for side, outputs, unique in zip(
            SIDES, output_by_arm[arm], output_by_arm["unique"], strict=True
        ):
            different, gains, losses, groups, spacing = paired_scores(
                rows, outputs, unique
            )
            paired[arm].update(
                {
                    f"{side}_outputs_differ": different,
                    f"{side}_exact_gained": gains,
                    f"{side}_exact_lost": losses,
                    f"{side}_source_files_differ": groups,
                }
            )
            paired[arm]["spacing"][side] = spacing
    return {
        "rows": len(rows),
        "source_files": len({row[2] for row in rows}),
        "totals": totals,
        "paired_vs_unique": paired,
    }


def input_transitions(rows, trace, score):
    """Compare exactness of each corrupt-side input and its actual output."""
    transitions = {}
    initial_exact = score["totals"]["unchanged"]["typo_exact"]
    for arm in ARMS:
        counts = Counter(
            (corrupt == target, witness["outputs"][arm][0] == target)
            for (corrupt, target, _), witness in zip(rows, trace, strict=True)
        )
        stayed_exact = counts[True, True]
        lost = counts[True, False]
        repaired = counts[False, True]
        stayed_wrong = counts[False, False]
        if (
            counts.total() != score["rows"]
            or stayed_exact + lost != initial_exact
            or stayed_exact + repaired != score["totals"][arm]["typo_exact"]
        ):
            raise ValueError("ACL input transitions disagree with exactness totals")
        transitions[arm] = {
            "initially_exact_stayed_exact": stayed_exact,
            "initially_exact_lost": lost,
            "initially_wrong_became_exact": repaired,
            "initially_wrong_stayed_wrong": stayed_wrong,
        }
    return transitions


def verify(rows, freeze_raw, screen, trace_raw, result):
    freeze = json.loads(freeze_raw)
    if (
        freeze["schema"] != "lexinorm-software-context-freeze-v1"
        or result["version"] != "lexinorm-acl-software-assessment-v1"
        or screen["freeze_sha256_lf"] != lf_sha(freeze_raw)
        or screen["reservation_sha256_lf"] != RESERVATION_SHA
        or any(
            result[key] != screen[key]
            for key in ("freeze_sha256_lf", "reservation_sha256_lf", "overlap")
        )
        or sha(trace_raw) != result["trace_sha256"]
    ):
        raise ValueError("ACL freeze, trace, or earlier overlap screen differs")
    trace = json.loads(trace_raw)
    score = calculate(rows, trace)
    overlap = screen["overlap"]
    if overlap["row_sides"] != 2 * score["rows"]:
        raise ValueError("ACL overlap screen is incomplete")
    for route in ("software", "exposed_github_either_direction"):
        counts = overlap[route]
        if not (
            0 <= counts["source_files"] <= min(counts["rows"], score["source_files"])
            and counts["rows"] <= score["rows"]
            and counts["rows"] <= counts["sides"] <= 2 * counts["rows"]
        ):
            raise ValueError("ACL overlap screen counts disagree")
    matched_documents = overlap["matched_software_documents"]
    if not 0 <= matched_documents <= freeze["input_documents"] or bool(
        matched_documents
    ) != bool(overlap["software"]["sides"]):
        raise ValueError("ACL overlap document count disagrees")
    if score != result["scores"]:
        raise ValueError("ACL report disagrees with independent output scoring")
    return {
        "rows": score["rows"],
        "source_files": score["source_files"],
        "arm_outputs": 2 * len(ARMS) * score["rows"],
        "verified_pairs": len(ARMS) - 1,
        "spacing_error_metric": "L1 distance between U+0020 counts at non-space offsets",
        "input_transition": input_transitions(rows, trace, score),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("acl-dir", "freeze", "screen", "trace", "result"):
        parser.add_argument("--" + arg, type=Path, required=True)
    args = parser.parse_args()
    try:
        raw = RESERVATION.read_bytes()
        if lf_sha(raw) != RESERVATION_SHA:
            raise ValueError("The ACL reservation differs from its frozen digest")
        rows = acl_rows(args.acl_dir, json.loads(raw))
        if len(rows) != 500 or len({row[2] for row in rows}) != 478:
            raise ValueError("ACL row and source denominators differ from registration")
        result = json.loads(args.result.read_bytes())
        verification = verify(
            rows,
            args.freeze.read_bytes(),
            json.loads(args.screen.read_bytes()),
            args.trace.read_bytes(),
            result,
        )
    except (KeyError, ValueError, TypeError, OSError) as error:
        parser.exit(2, f"ACL assessment verification incomplete: {error}\n")
    print(
        json.dumps(
            {
                "version": "lexinorm-acl-software-verified-v1",
                "assessment": result,
                "verification": verification,
            },
            sort_keys=True,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
