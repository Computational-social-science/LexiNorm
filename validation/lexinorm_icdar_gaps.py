"""Evaluate the frozen reference-blind gap decoder on reserved ICDAR English members."""

import argparse
import json
import re
import zlib
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path, PurePosixPath

from lexinorm_ranked_gaps import CORPUS_COUNTS, CORPUS_SHA256, load_corpus
from lexinorm_software_context import FLAGS, validate_environment

from spelling_checker.checker import SpellingChecker
from spelling_checker.gap_model import (
    Gap,
    GapModel,
    ProtectedSpan,
    apply_gaps,
    eligible_gaps,
)

RESERVATION = Path(__file__).with_name("lexinorm-icdar-english-reservation.json")
LABELS = ("OCR_toInput", "OCR_aligned", "GS_aligned")
DIRECTIONS = ("insert_space", "delete_space")
METRICS = (
    "gaps",
    "scorable",
    "excluded",
    "initial_errors",
    "edits",
    "gains",
    "losses",
    "unscorable_edits",
)


class AlignmentError(ValueError):
    """A member cannot be interpreted under the registered alignment contract."""


@dataclass(frozen=True)
class Alignment:
    ocr: str
    ocr_aligned: str
    gold_aligned: str


def parse_alignment(raw: bytes) -> Alignment:
    """Read the three ordered fields and preserve their contents exactly."""
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise AlignmentError("invalid_utf8") from error
    lines = text.split("\n")
    lines[:-1] = [line.removesuffix("\r") for line in lines[:-1]]
    if lines[-1] == "":
        lines.pop()
    if len(lines) != len(LABELS):
        raise AlignmentError("wrong_field_count")
    fields = []
    for line, label in zip(lines, LABELS, strict=True):
        header, bracket, value = line.partition("]")
        accepted = (
            ("[GS_aligned", "[ GS_aligned") if label == "GS_aligned" else (f"[{label}",)
        )
        if bracket != "]" or header not in accepted:
            raise AlignmentError("unexpected_field_label_or_order")
        fields.append(value)
    ocr, ocr_aligned, gold = fields
    if len(ocr_aligned) != len(gold):
        raise AlignmentError("unequal_alignment_width")
    if "@" in ocr:
        raise AlignmentError("ambiguous_literal_ocr_at")
    if ocr_aligned.replace("@", "") != ocr:
        raise AlignmentError("ocr_alignment_does_not_recover_input")
    return Alignment(ocr, ocr_aligned, gold)


def predict(
    text: str,
    model: GapModel,
    protected_spans: Callable[[str], Iterable[ProtectedSpan]],
) -> tuple[list[Gap], str]:
    """Decode from literal OCR alone and return the applied gaps and output."""
    protected = list(protected_spans(text))
    edits = sorted(
        (score.gap for score in model.rank(text, protected) if score.high_confidence),
        key=lambda gap: gap.offset,
    )
    return edits, apply_gaps(text, edits, protected)


def empty_counts() -> dict[str, dict[str, int]]:
    return {direction: dict.fromkeys(METRICS, 0) for direction in DIRECTIONS}


def score_alignment(
    alignment: Alignment, edits: Iterable[Gap]
) -> dict[str, dict[str, int]]:
    """Count gains and losses on aligned anchors, including protected abstentions."""
    applied = list(edits)
    selected = set(applied)
    if len(selected) != len(applied):
        raise ValueError("Repeated applied gap")
    columns = [i for i, char in enumerate(alignment.ocr_aligned) if char != "@"]
    gold = alignment.gold_aligned
    counts = empty_counts()
    for gap in eligible_gaps(alignment.ocr):
        direction = "delete_space" if gap.present else "insert_space"
        metrics = counts[direction]
        metrics["gaps"] += 1
        changed = gap in selected
        if changed:
            selected.remove(gap)
            metrics["edits"] += 1
        left, right = gap.offset - 1, gap.offset + gap.present
        left_column, right_column = columns[left], columns[right]
        interior = gold[left_column + 1 : right_column].replace("@", "")
        if (
            gold[left_column] != alignment.ocr[left]
            or gold[right_column] != alignment.ocr[right]
            or interior not in ("", " ")
        ):
            metrics["excluded"] += 1
            metrics["unscorable_edits"] += changed
            continue
        metrics["scorable"] += 1
        incorrect = gap.present != (interior == " ")
        metrics["initial_errors"] += incorrect
        metrics["gains"] += changed and incorrect
        metrics["losses"] += changed and not incorrect
    if selected:
        raise ValueError("Applied gap is absent from original OCR gaps")
    return counts


def load_listing(raw: bytes, reservation: dict) -> list[dict]:
    """Validate the full member listing against the reserved central-directory digest."""
    if sha256(raw).hexdigest() != reservation["listing_sha256"]:
        raise ValueError("Reserved ICDAR listing SHA-256 differs")
    records = json.loads(raw)
    if not isinstance(records, list) or len(records) != reservation["count"]:
        raise ValueError("Reserved ICDAR listing has unexpected coverage")
    paths = []
    total = 0
    directory = PurePosixPath(reservation["prefix"], reservation["group"])
    for record in records:
        if (
            not isinstance(record, dict)
            or list(record) != ["bytes", "crc32", "path"]
            or type(record["bytes"]) is not int
            or record["bytes"] < 0
            or not isinstance(record["crc32"], str)
            or not re.fullmatch(r"[0-9a-f]{8}", record["crc32"])
            or not isinstance(record["path"], str)
        ):
            raise ValueError("Invalid reserved ICDAR listing entry")
        path = PurePosixPath(record["path"])
        if (
            path.parent != directory
            or path.suffix != ".txt"
            or path.as_posix() != record["path"]
            or "\\" in record["path"]
        ):
            raise ValueError("Invalid reserved ICDAR member path")
        paths.append(record["path"])
        total += record["bytes"]
    if paths != sorted(set(paths)) or total != reservation["total_uncompressed_bytes"]:
        raise ValueError("Reserved ICDAR listing differs in order, uniqueness or size")
    return records


def evaluate_members(
    root: Path,
    records: Iterable[dict],
    model: GapModel,
    protected_spans: Callable[[str], Iterable[ProtectedSpan]],
) -> tuple[dict, list[dict]]:
    """Evaluate each verified, conforming member and retain coverage failures."""
    totals = empty_counts()
    members = []
    trace = []
    verified = 0
    net_members = dict.fromkeys(("positive", "tied", "negative", "indeterminate"), 0)
    for record in records:
        path = record["path"]
        row = {"path": path}
        witness = {"path": path}
        members.append(row)
        trace.append(witness)
        try:
            raw = (root / path).read_bytes()
        except FileNotFoundError:
            row["status"] = "missing_member"
        except OSError:
            row["status"] = "unreadable_member"
        else:
            witness["member_sha256"] = sha256(raw).hexdigest()
            if (
                len(raw) != record["bytes"]
                or f"{zlib.crc32(raw):08x}" != record["crc32"]
            ):
                row["status"] = "member_integrity_mismatch"
            else:
                verified += 1
                try:
                    alignment = parse_alignment(raw)
                except AlignmentError as error:
                    row["status"] = str(error)
                else:
                    edits, output = predict(alignment.ocr, model, protected_spans)
                    counts = score_alignment(alignment, edits)
                    net = sum(c["gains"] - c["losses"] for c in counts.values())
                    outcome = (
                        "positive" if net > 0 else "negative" if net < 0 else "tied"
                    )
                    row.update(status="scored", counts=counts, net=outcome)
                    witness.update(
                        ocr_sha256=sha256(alignment.ocr.encode("utf-8")).hexdigest(),
                        output_sha256=sha256(output.encode("utf-8")).hexdigest(),
                        applied_offsets=[gap.offset for gap in edits],
                    )
                    for direction in DIRECTIONS:
                        for metric in METRICS:
                            totals[direction][metric] += counts[direction][metric]
        witness["status"] = row["status"]
        net_members[row.get("net", "indeterminate")] += 1

    errors = sum(c["initial_errors"] for c in totals.values())
    gains = sum(c["gains"] for c in totals.values())
    losses = sum(c["losses"] for c in totals.values())
    aligned = len(members) - net_members["indeterminate"]
    reasons = []
    if verified != len(members):
        reasons.append("incomplete_verified_members")
    if aligned != verified:
        reasons.append("alignment_contract_failure")
    if errors == 0:
        reasons.append("zero_scorable_initial_errors")
    status = (
        "indeterminate" if reasons else "supported" if gains > losses else "refuted"
    )
    return {
        "status": status,
        "indeterminate_reasons": reasons,
        "reserved_members": len(members),
        "verified_members": verified,
        "scored_members": aligned,
        "eligible_subset_totals": totals,
        "initial_errors": errors,
        "gains": gains,
        "losses": losses,
        "member_net_counts": net_members,
        "members": members,
    }, trace


def run(args):
    if args.trace.exists():
        raise ValueError("Private trace path already exists")
    reservation = json.loads(RESERVATION.read_bytes())["reserved_members"]
    records = load_listing(args.listing.read_bytes(), reservation)
    raw = args.corpus.read_bytes()
    if sha256(raw).hexdigest() != CORPUS_SHA256:
        raise ValueError("Frozen training corpus SHA-256 differs")
    validate_environment(args.data_dir)
    checker = SpellingChecker(args.data_dir, split_policy="unique", **FLAGS)
    document_count, texts = load_corpus(raw)
    if (document_count, len(texts)) != CORPUS_COUNTS:
        raise ValueError("Frozen training corpus counts differ")
    summary, members = evaluate_members(
        args.data_root, records, GapModel.fit(texts), checker._protected_spans
    )
    provenance = {
        "version": 1,
        "corpus_sha256": CORPUS_SHA256,
        "listing_sha256": reservation["listing_sha256"],
    }
    trace = (
        json.dumps({**provenance, "members": members}, sort_keys=True) + "\n"
    ).encode("utf-8")
    with args.trace.open("xb") as stream:
        stream.write(trace)
    return {**provenance, **summary, "trace_sha256": sha256(trace).hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("data-root", "listing", "corpus", "data-dir", "trace"):
        parser.add_argument("--" + name, type=Path, required=True)
    try:
        outcome = run(parser.parse_args())
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(2, f"ICDAR gap evaluation failed ({type(error).__name__})\n")
    print(json.dumps(outcome, sort_keys=True))


if __name__ == "__main__":
    main()
