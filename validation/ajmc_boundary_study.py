"""Evaluate left-edge projections against frozen AjMC print coordinates."""

import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path

if __package__:
    from .ajmc_context_sources import frames
    from .ajmc_context_study import checked_mentions, provisional
    from .ajmc_prefix_trim import last_lexical, trim
    from .ajmc_span_locator import fingerprint
    from .verify_ajmc_span_locator import tokens
else:
    from ajmc_context_sources import frames
    from ajmc_context_study import checked_mentions, provisional
    from ajmc_prefix_trim import last_lexical, trim
    from ajmc_span_locator import fingerprint
    from verify_ajmc_span_locator import tokens

ARMS = ("unchanged", "last_word", "context")
KNOWN = {
    ("sophoclesplaysa05campgoog_0050_30", 0, 6),
    ("sophoclesplaysa05campgoog_0146_50", 0, 4),
}
PAIRS = (("unchanged", "last_word"), ("unchanged", "context"), ("last_word", "context"))
OUTCOMES = ("exact", "wrong_interval", "abstained", "wrong_page", "unresolved", "mixed")
STRATA = ("equal", "different", "unresolved", "mixed")


def digest(raw):
    return hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()


def has_text(token):
    return any(character.isalnum() for character in token)


def audited_projections(before, line, lo, hi):
    left = [part for part, _, _ in tokens(before)]
    selected = [
        (word, start) for word, start, end in tokens(line) if lo <= start < end <= hi
    ]
    right_start = max((start for word, start in selected if has_text(word)), default=lo)
    witnessed = []
    for index, (_, offset) in enumerate(selected):
        removed = [word for word, _ in selected[:index]]
        if (
            offset <= right_start
            and removed
            and any(has_text(word) for word in removed)
            and left[-len(removed) :] == removed
        ):
            witnessed.append(offset)
    word = last_lexical(line, lo, hi)
    context = trim(before, line, lo, hi)
    if word != (right_start, hi) or context != (max(witnessed, default=lo), hi):
        raise ValueError("Projection differs from independent suffix enumeration")
    return {"unchanged": (lo, hi), "last_word": word, "context": context}


def key(row):
    return row["page"], row["document"], row["mention"]


def verified_sources(raw, lines, assignments, records, report):
    rebuilt = list(checked_mentions(raw, assignments))
    if (
        assignments != report["wrong_page_assignments"]
        or [fingerprint(record) for record in records]
        != report["checked_mention_digests"]
        or len(rebuilt) != len(records)
    ):
        raise ValueError("Context ledger differs from the bound report")
    result = {}
    seen = set()
    for (entry, passage), row in zip(rebuilt, records, strict=True):
        if row["wrong_page"] != assignments[entry["page"]] or any(
            row[field] != value for field, value in entry.items()
        ):
            raise ValueError("Original OCR record differs")
        if key(row) in seen:
            raise ValueError("Repeated record identity")
        seen.add(key(row))
        if row["type"] == "pers":
            result[key(row)] = row, passage
    return result


def written_coordinate(reference, line_texts, pngs):
    status = reference["status"]
    line, lo, hi, reading, blob = (
        reference[field]
        for field in ("line", "start", "end", "reading", "png_git_blob")
    )
    if status == "unresolved":
        if any(field is not None for field in (line, lo, hi, reading, blob)):
            raise ValueError("Unresolved print witness carries definitive coordinates")
        return None
    if (
        status not in ("equal", "different")
        or line not in line_texts
        or type(lo) is not int
        or type(hi) is not int
        or not 0 <= lo < hi <= len(line_texts[line])
        or reading != line_texts[line][lo:hi]
        or blob is None
        or pngs.get(line) != blob
        or (status == "equal") != (reading == reference["observed"])
    ):
        raise ValueError("Print witness differs from the pinned source line or scan")
    return line, lo, hi


def score_occurrence(row, passage, reference, lines, pngs):
    if reference["observed"] != row["observed"]:
        raise ValueError("Print witness is paired with a different OCR occurrence")
    line_texts = lines[row["page"]]
    expected = written_coordinate(reference, line_texts, pngs)
    proposed = provisional(row, "right_only")
    incumbent = provisional(row, "baseline")
    if incumbent is not None and incumbent != proposed:
        raise ValueError(
            "Context comparison changed an already issued baseline interval"
        )
    if proposed is None:
        outcome = (
            "wrong_page"
            if row["correct"]["right_only"]["status"] == "unique"
            and row["wrong"]["right_only"]["status"] == "unique"
            else "abstained"
        )
        outputs = {arm: {"coordinate": None, "outcome": outcome} for arm in ARMS}
    else:
        name, start, end = proposed
        if incumbent is None:
            choices = audited_projections(
                passage[: row["source_start"]], line_texts[name], start, end
            )
        else:
            choices = dict.fromkeys(ARMS, (start, end))
        outputs = {}
        for arm, (lo, hi) in choices.items():
            coordinate = (name, lo, hi)
            outcome = "exact" if coordinate == expected else "wrong_interval"
            if expected is None:
                outcome = "unresolved"
            outputs[arm] = {"coordinate": coordinate, "outcome": outcome}
    return {
        "identity": key(row),
        "reference": expected,
        "stratum": reference["status"],
        "arms": outputs,
    }


def load_references(frame, packet, sources, bindings):
    if packet["version"] != 1 or packet["ocr_commit"] != bindings["ocr_commit"]:
        raise ValueError("Print witness set uses a different source release")
    blob_key = "development_blob" if frame == "development" else "training_blob"
    if packet.get(blob_key) != bindings[blob_key]:
        raise ValueError("Print witness set uses a different OCR release")
    if frame == "training":
        selected = {
            k
            for k, (row, _) in sources.items()
            if provisional(row, "baseline") is None
            and provisional(row, "right_only") is not None
        }
    else:
        selected = set(sources)
        if packet["total_annotated_people"] != len(selected):
            raise ValueError("Development person census differs")
    references = {}
    for row in packet["rows"]:
        if frame == "development":
            row = {"page": packet["page"], **row}
        identity = key(row)
        if identity in references:
            raise ValueError("Repeated print witness")
        references[identity] = row
    if references.keys() != selected:
        raise ValueError(
            "Print witnesses do not cover the full registered occurrence set"
        )
    return references


def paired(rows, first, second):
    earlier = {r["identity"] for r in rows if r["arms"][first]["outcome"] == "exact"}
    later = {r["identity"] for r in rows if r["arms"][second]["outcome"] == "exact"}
    return {
        "gained": sorted(later - earlier),
        "lost": sorted(earlier - later),
        "retained": sorted(earlier & later),
    }


def counts(rows):
    result = {
        arm: {stratum: dict.fromkeys(OUTCOMES, 0) for stratum in STRATA} for arm in ARMS
    }
    for row in rows:
        for arm in ARMS:
            result[arm][row["stratum"]][row["arms"][arm]["outcome"]] += 1
    return result


def by_physical_interval(rows):
    groups = defaultdict(list)
    for row in rows:
        if row["reference"] is not None:
            groups[row["reference"]].append(row)
    distinct, disagreements = [], []
    for coordinate, group in sorted(groups.items()):
        strata = {row["stratum"] for row in group}
        arms = {}
        conflicted = []
        for arm in ARMS:
            outcomes = {row["arms"][arm]["outcome"] for row in group}
            coordinates = {row["arms"][arm]["coordinate"] for row in group}
            if len(outcomes) > 1 or len(coordinates) > 1:
                conflicted.append(arm)
            arms[arm] = {
                "outcome": next(iter(outcomes)) if len(outcomes) == 1 else "mixed"
            }
        if conflicted or len(strata) > 1:
            disagreements.append(
                {
                    "reference": coordinate,
                    "occurrences": [row["identity"] for row in group],
                    "arms": conflicted,
                    "strata": sorted(strata),
                }
            )
        distinct.append(
            {
                "identity": coordinate,
                "stratum": next(iter(strata)) if len(strata) == 1 else "mixed",
                "arms": arms,
            }
        )
    return distinct, disagreements


def frame_summary(rows):
    distinct, disagreements = by_physical_interval(rows)
    return {
        "counts": counts(rows),
        "distinct_counts": counts(distinct),
        "paired": {f"{a}_to_{b}": paired(rows, a, b) for a, b in PAIRS},
        "distinct_paired": {f"{a}_to_{b}": paired(distinct, a, b) for a, b in PAIRS},
        "occurrences": len(rows),
        "verified_physical_intervals": len(distinct),
        "disagreements": disagreements,
        "rows": rows,
    }


def evaluate_gate(training, development):
    training_pairs = training["distinct_paired"]
    change = training_pairs["unchanged_to_context"]
    comparison = training_pairs["last_word_to_context"]
    development_loss = development["distinct_paired"]["unchanged_to_context"]["lost"]
    changed = {
        row["reference"] for row in training["rows"] if row["stratum"] == "different"
    }
    recovered = set(change["gained"] + change["retained"]) & changed & KNOWN
    checks = {
        "training_net_exact_gain": len(change["gained"]) > len(change["lost"]),
        "training_retains_all_exacts": not change["lost"],
        "recovers_both_known_noisy_intervals": recovered == KNOWN,
        "training_beats_last_word": len(comparison["gained"]) > len(comparison["lost"]),
        "development_retains_all_exacts": not development_loss,
    }
    primary = (
        checks["training_net_exact_gain"]
        and checks["training_retains_all_exacts"]
        and checks["recovers_both_known_noisy_intervals"]
    )
    return {
        **checks,
        "primary": "PASS" if primary else "FAIL",
        "left_context_attribution": "PASS" if all(checks.values()) else "FAIL",
        "known_noisy_intervals_recovered": sorted(recovered),
    }


def run(args):
    context_raw = args.context.read_bytes()
    private_raw = args.private.read_bytes()
    context, private = json.loads(context_raw), json.loads(private_raw)
    bindings, inputs = frames(args.data_dir)
    if (
        context["version"] != 1
        or context["bindings"] != bindings
        or private.keys() != inputs.keys()
        or context["frames"].keys() != inputs.keys()
    ):
        raise ValueError("Context study source bindings differ")
    tree = json.loads((args.data_dir / "gt-tree.json").read_bytes())
    pngs = {
        Path(item["path"]).stem: item["sha"]
        for item in tree["tree"]
        if "/GT-pairs/" in item["path"] and item["path"].endswith(".png")
    }
    reference_files = {
        "training": args.train_reference,
        "development": args.dev_reference,
    }
    summaries, reference_hashes = {}, {}
    for frame, (raw, lines, assignments) in inputs.items():
        sources = verified_sources(
            raw, lines, assignments, private[frame], context["frames"][frame]
        )
        ref_raw = reference_files[frame].read_bytes()
        reference_hashes[frame] = digest(ref_raw)
        references = load_references(frame, json.loads(ref_raw), sources, bindings)
        rows = [
            score_occurrence(*sources[identity], ref, lines, pngs)
            for identity, ref in sorted(references.items())
        ]
        summaries[frame] = frame_summary(rows)
    return {
        "version": 1,
        "bindings": {
            **bindings,
            "context_sha256_lf": digest(context_raw),
            "private_sha256_lf": digest(private_raw),
            "references_sha256_lf": reference_hashes,
        },
        "frames": summaries,
        "gate": evaluate_gate(summaries["training"], summaries["development"]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("context", "private", "train-reference", "dev-reference", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--data-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("Use a fresh output path in an existing directory")
    try:
        report = run(args)
        with args.output.open("xb") as stream:
            stream.write((json.dumps(report, indent=2, sort_keys=True) + "\n").encode())
    except (OSError, ValueError, KeyError, TypeError) as err:
        parser.exit(2, f"Boundary replay failed: {err}\n")


if __name__ == "__main__":
    main()
