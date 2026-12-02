"""Replay frozen RFC endorsement on the previously exposed ICDAR English alignment."""

import argparse
import json
import zlib
from collections import Counter, defaultdict
from pathlib import Path

from clean_census_matched import matched
from lexinorm_clean_work_probe import frozen_resources, rows_to_edits, write_json
from lexinorm_icdar_gaps import (
    DIRECTIONS,
    RESERVATION,
    load_listing,
    parse_alignment,
    score_alignment,
)
from lexinorm_ranked_gaps import CORPUS_SHA256
from lexinorm_rfc_gap_selection import file_sha256
from verify_clean_passage import digest

from spelling_checker.gap_model import Gap

PREVIOUS_SHA = "f89acdf1fc5716cc07df5008cf8b1ecb60243542064e3e97fe677e6e9265f161"
CONTROLS = ("local", "allocation")
METRIC_NAMES = ("gains", "losses", "unscorable_edits")


def read_member_bytes(data_root, listing):
    members = []
    for record in listing:
        raw = (data_root / record["path"]).read_bytes()
        if len(raw) != record["bytes"] or f"{zlib.crc32(raw):08x}" != record["crc32"]:
            raise ValueError("Reserved member bytes or CRC differ")
        members.append(raw)
    return members


def literal_ocr(raw):
    first, newline, _ = raw.partition(b"\n")
    label, boundary, text = first.removesuffix(b"\r").decode("utf-8-sig").partition("]")
    if not newline or not boundary or label != "[OCR_toInput":
        raise ValueError("Missing original OCR field")
    return text


def select(texts, model, protected, context):
    blind = rows_to_edits(
        ((str(index), text) for index, text in enumerate(texts)),
        model,
        protected,
        context,
    )
    ranked, endorsement = [], []
    for index, (text, prediction) in enumerate(zip(texts, blind, strict=True)):
        gaps = list(model.rank(text, protected(text)))
        if prediction.id != str(index) or prediction.eligible_gaps != len(gaps):
            raise ValueError("Production and replay input ranks disagree")
        ranked.extend(
            (gap.rank_key(index), (index, gap.offset, gap.present))
            for gap in gaps
            if gap.high_confidence
        )
        endorsement.extend((index, *edit) for edit in prediction.edits)
    if len(endorsement) != len(set(endorsement)):
        raise ValueError("Repeated endorsement coordinate")
    pool = [edit for _, edit in sorted(ranked)]
    arms = {
        "copy": [],
        "unrestricted": pool,
        "rfc": endorsement,
        **(matched(pool, endorsement) or {}),
    }
    by_member = [{name: [] for name in arms} for _ in texts]
    for name, edits in arms.items():
        for index, offset, present in edits:
            by_member[index][name].append((offset, present))
    return [
        {name: sorted(edits) for name, edits in member.items()} for member in by_member
    ]


def net(counts):
    return sum(row["gains"] - row["losses"] for row in counts.values())


def disposition(counts):
    value = net(counts)
    return "positive" if value > 0 else "negative" if value < 0 else "tied"


def score_member(alignment, choices):
    edits = {
        name: [Gap(offset, present) for offset, present in coordinates]
        for name, coordinates in choices.items()
    }
    result = {name: score_alignment(alignment, gaps) for name, gaps in edits.items()}
    rfc = set(edits["rfc"])
    pairs = {}
    for name in CONTROLS:
        if name not in edits:
            continue
        control = set(edits[name])
        pairs[name] = {}
        for side, unique in (
            ("only_rfc", rfc - control),
            ("only_control", control - rfc),
        ):
            counts = score_alignment(alignment, unique)
            pairs[name][side] = {
                direction: {name: row[name] for name in METRIC_NAMES}
                for direction, row in counts.items()
            }
    return {"arms": result, "paired_against_controls": pairs}


def add_counts(totals, result):
    for direction, row in result.items():
        totals[direction].update(row)


def describe_counts(counts):
    gains, losses, unknown = (counts[key] for key in METRIC_NAMES)
    scorable = gains + losses
    if scorable + unknown != counts["edits"]:
        raise ValueError("Invalid issuance partition")
    total = gains - losses
    return {
        **counts,
        "scorable_issued": scorable,
        "conditional_precision": gains / scorable if scorable else None,
        "net": total,
        "surviving_errors": counts["initial_errors"] - total,
        "sensitivity_net": [total - unknown, total + unknown],
    }


def summarize(members, previous):
    totals = defaultdict(lambda: {d: Counter() for d in DIRECTIONS})
    partitions = defaultdict(
        lambda: {
            side: {d: Counter() for d in DIRECTIONS}
            for side in ("only_rfc", "only_control")
        }
    )
    dispositions = defaultdict(lambda: Counter(positive=0, negative=0, tied=0))
    prior_members = previous["members"]
    for member, old in zip(members, prior_members, strict=True):
        unrestricted = member["arms"]["unrestricted"]
        if old != {
            "path": member["path"],
            "status": "scored",
            "counts": unrestricted,
            "net": disposition(unrestricted),
        }:
            raise ValueError("Unrestricted local replay differs from prior member")
        for name, counts in member["arms"].items():
            add_counts(totals[name], counts)
            dispositions[name][disposition(counts)] += 1
        for name, pair in member["paired_against_controls"].items():
            for side, counts in pair.items():
                add_counts(partitions[name][side], counts)
    unrestricted = totals["unrestricted"]
    if unrestricted != previous["eligible_subset_totals"] or tuple(
        sum(row[metric] for row in unrestricted.values())
        for metric in ("gaps", "scorable", "initial_errors")
    ) != (44550, 35261, 129):
        raise ValueError(
            "Unrestricted local totals or eligibility differ from frozen result"
        )
    rfc = totals["rfc"]
    budget = sum(row["edits"] for row in rfc.values())
    if bool(budget) != (set(CONTROLS) <= totals.keys()) or any(
        sum(row["edits"] for row in totals[name].values()) != budget
        for name in CONTROLS
        if name in totals
    ):
        raise ValueError("Matched issuance differs")
    for name, sides in partitions.items():
        control = totals[name]
        for direction in DIRECTIONS:
            for metric in METRIC_NAMES:
                if (
                    sides["only_rfc"][direction][metric]
                    - sides["only_control"][direction][metric]
                    != rfc[direction][metric] - control[direction][metric]
                ):
                    raise ValueError("Paired differences do not reproduce arm totals")
    criteria = {
        "positive_rfc_issuance": budget > 0,
        "repairs_both_directions": all(row["gains"] > 0 for row in rfc.values()),
        "strict_net_gain_vs_copy": net(rfc) > 0,
        **{
            f"greater_net_than_{name}": (
                net(rfc) > net(totals[name]) if name in totals else None
            )
            for name in CONTROLS
        },
    }
    return {
        "rfc_issuance": budget,
        "arms": {
            name: {
                "directions": {d: describe_counts(row) for d, row in counts.items()},
                "member_outcomes": dispositions[name],
            }
            for name, counts in totals.items()
        },
        "paired_against_controls": partitions,
        "criteria": criteria,
        "status": (
            "INDETERMINATE"
            if budget == 0
            else "PASS" if all(criteria.values()) else "FAIL"
        ),
    }


def run(args):
    reservation = json.loads(RESERVATION.read_bytes())["reserved_members"]
    listing = load_listing(args.listing.read_bytes(), reservation)
    raw = read_member_bytes(args.data_root, listing)
    model, protected, context, index_digest = frozen_resources(args)
    texts = [literal_ocr(member) for member in raw]
    decisions = select(texts, model, protected, context)
    # All arm coordinates are fixed before interpreting the alignment or gold.
    previous_raw = args.previous.read_bytes().replace(b"\r\n", b"\n")
    if digest(previous_raw) != PREVIOUS_SHA:
        raise ValueError("Prior unrestricted report SHA-256 differs")
    previous = json.loads(previous_raw)
    if (
        len(listing) != 48
        or previous["listing_sha256"] != reservation["listing_sha256"]
        or previous["corpus_sha256"] != CORPUS_SHA256
        or previous["verified_members"] != 48
        or previous["scored_members"] != 48
    ):
        raise ValueError("Frozen comparison scope differs")
    members, witness = [], []
    for record, member, text, choices in zip(
        listing, raw, texts, decisions, strict=True
    ):
        alignment = parse_alignment(member)
        if alignment.ocr != text:
            raise ValueError("Literal and aligned OCR inputs disagree")
        path = record["path"]
        witness.append(
            {
                "path": path,
                "member_sha256": digest(member),
                "ocr_sha256": digest(text.encode()),
                "choices": choices,
            }
        )
        members.append({"path": path, **score_member(alignment, choices)})
    if file_sha256(args.rfc_index) != index_digest:
        raise ValueError("Frozen RFC index changed")
    bindings = {
        "prior_report_sha256_lf": PREVIOUS_SHA,
        "listing_sha256": reservation["listing_sha256"],
        "corpus_sha256": CORPUS_SHA256,
        "rfc_index_sha256": index_digest,
    }
    return (
        {
            "version": 1,
            "bindings": bindings,
            "members": members,
            **summarize(members, previous),
        },
        {"version": 1, "bindings": bindings, "members": witness},
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    validation = Path(__file__).resolve().parent
    data = validation.parent / ".local-data"
    icdar = data / "icdar-2019-intake"
    for flag, path in {
        "data-root": icdar,
        "listing": icdar / "english-members.json",
        "previous": validation / "lexinorm-icdar-ranked-gaps.json",
        "corpus": data / "software-context/corpus.jsonl",
        "data-dir": data,
        "rfc-index": data / "rfc-context/context.sqlite3",
    }.items():
        parser.add_argument("--" + flag, type=Path, default=path)
    for flag in ("output", "private-output"):
        parser.add_argument("--" + flag, type=Path, required=True)
    args = parser.parse_args()
    try:
        paths = {args.output.resolve(), args.private_output.resolve()}
        if len(paths) != 2 or any(path.exists() for path in paths):
            raise ValueError("Use distinct, fresh output paths")
        report, private = run(args)
        write_json(args.private_output, private)
        report["private_witness_sha256"] = file_sha256(args.private_output)
        write_json(args.output, report)
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(2, f"ICDAR endorsement replay failed: {error}\n")


if __name__ == "__main__":
    main()
