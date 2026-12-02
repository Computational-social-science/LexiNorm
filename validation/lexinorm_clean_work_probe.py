"""Replay the frozen RFC endorsement rule on reference-blind prose."""

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path

import lexinorm_acl_assessment as acl
from lexinorm_ranked_gaps import CORPUS_COUNTS, CORPUS_SHA256, load_corpus
from lexinorm_rfc_abstention import SELECTION_SHA, promotes
from lexinorm_rfc_context import read_freeze
from lexinorm_rfc_gap_selection import (
    RANKED_TRACE_SHA256,
    RFC_FREEZE,
    evidence_tier,
    file_sha256,
    flank_evidence,
)
from lexinorm_software_context import FLAGS, validate_environment
from verify_ranked_gaps import parse_json, read_gaps

from spelling_checker.boundary_context import BoundaryContext, BoundaryProvenance
from spelling_checker.checker import SpellingChecker
from spelling_checker.gap_model import GapModel, apply_gaps

RECORD_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")


@dataclass(frozen=True)
class Prediction:
    id: str
    eligible_gaps: int
    edits: tuple[tuple[int, bool], ...]


def rows_to_edits(rows, model, protected_spans, context):
    """Return source code-point offsets with their original U+0020 presence."""
    predictions = []
    for record_id, source in rows:
        protected = protected_spans(source)
        gaps = model.rank(source, protected)
        chosen = []
        for gap in gaps:
            if gap.high_confidence:
                _, closed, opened = flank_evidence(source, gap, context)
                if evidence_tier(gap.present, closed, opened) == 1:
                    chosen.append(gap.gap)
        if chosen and apply_gaps(source, chosen, protected) == source:
            raise ValueError("Selected toggles did not change the input")
        positions = tuple(sorted((gap.offset, gap.present) for gap in chosen))
        predictions.append(Prediction(record_id, len(gaps), positions))
    return predictions


def read_input(path, expected_sha):
    raw = path.read_bytes()
    if acl.sha(raw) != expected_sha:
        raise ValueError("Blind input digest differs")
    rows = []
    seen = set()
    for number, line in enumerate(
        raw.decode("utf-8").removesuffix("\n").split("\n"), 1
    ):
        record = parse_json(line)
        if (
            not isinstance(record, dict)
            or record.keys() != {"id", "text"}
            or not isinstance(record["id"], str)
            or not RECORD_ID.fullmatch(record["id"])
            or not isinstance(record["text"], str)
            or any(char in record["text"] for char in "\r\n\0")
            or record["id"] in seen
        ):
            raise ValueError(f"Invalid or repeated blinded record at line {number}")
        record["text"].encode("utf-8")
        seen.add(record["id"])
        rows.append((record["id"], record["text"]))
    if not rows:
        raise ValueError("Blind input contains no records")
    return rows


def frozen_resources(args):
    raw = args.corpus.read_bytes()
    if acl.sha(raw) != CORPUS_SHA256:
        raise ValueError("Frozen training corpus SHA-256 differs")
    freeze = read_freeze(RFC_FREEZE.read_bytes())
    index_digest = file_sha256(args.rfc_index)
    if index_digest != freeze["context_index_sha256"]:
        raise ValueError("Frozen RFC index SHA-256 differs")
    validate_environment(args.data_dir)
    checker = SpellingChecker(args.data_dir, split_policy="unique", **FLAGS)
    count, texts = load_corpus(raw)
    if (count, len(texts)) != CORPUS_COUNTS:
        raise ValueError("Training corpus document counts differ")
    context = BoundaryContext(args.rfc_index)
    if context.provenance != BoundaryProvenance(
        freeze["corpus_sha256"], freeze["input_documents"], freeze["unique_documents"]
    ):
        raise ValueError("Frozen RFC context provenance differs")
    return GapModel.fit(texts), checker._protected_spans, context, index_digest


def parity(args, model, protected, context):
    raw_trace = args.ranked_trace.read_bytes()
    raw_selection = args.selections.read_bytes()
    if (
        acl.sha(raw_trace) != RANKED_TRACE_SHA256
        or acl.sha(raw_selection) != SELECTION_SHA
    ):
        raise ValueError("Frozen ACL trace or selection SHA-256 differs")
    trace = parse_json(raw_trace)["rows"]
    selection = parse_json(raw_selection)["sides"]
    rows = acl.inputs(args.acl_dir)
    summaries = {}
    for column, side in enumerate(("corrupt", "clean")):
        predictions = rows_to_edits(
            ((str(i), row[column]) for i, row in enumerate(rows)),
            model,
            protected,
            context,
        )
        ranked = [
            {gap.offset: gap for gap in read_gaps(i, row[column], witness[side])}
            for i, (row, witness) in enumerate(zip(rows, trace, strict=True))
        ]
        expected = {
            (row, offset, ranked[row][offset].present)
            for row, offset, flank, closed, opened in selection[side]["evidence"]
            if promotes(ranked[row][offset], (row, offset, flank, closed, opened))
        }
        actual = {
            (row, offset, present)
            for row, item in enumerate(predictions)
            for offset, present in item.edits
        }
        if actual != expected or any(
            item.eligible_gaps != len(witness)
            for item, witness in zip(predictions, ranked, strict=True)
        ):
            raise ValueError(f"ACL coordinates or eligibility counts differ on {side}")
        summaries[side] = {"edits": len(actual), "rows": len(rows)}
    return {"ranked_trace_sha256": acl.sha(raw_trace), "sides": summaries}


def write_json(path, report):
    with path.open("xb") as destination:
        destination.write(
            (json.dumps(report, indent=2, sort_keys=True) + "\n").encode()
        )


def score(args, model, protected, context, index_digest):
    records = read_input(args.input, args.input_sha256)
    predictions = rows_to_edits(records, model, protected, context)
    if file_sha256(args.rfc_index) != index_digest:
        raise ValueError("RFC index changed during probe")
    report = {
        "version": 1,
        "input_sha256": args.input_sha256,
        "rfc_index_sha256": index_digest,
        "training_corpus_sha256": CORPUS_SHA256,
        "rows": [
            {
                "id": item.id,
                "changed": bool(item.edits),
                "eligible_gaps": item.eligible_gaps,
                "edits": len(item.edits),
            }
            for item in predictions
        ],
        "totals": {
            "rows": len(predictions),
            "changed_rows": sum(bool(item.edits) for item in predictions),
            "eligible_gaps": sum(item.eligible_gaps for item in predictions),
            "edits": sum(len(item.edits) for item in predictions),
        },
    }
    if args.private_output is not None:
        write_json(
            args.private_output,
            {
                "input_sha256": args.input_sha256,
                "rows": [{"id": item.id, "edits": item.edits} for item in predictions],
            },
        )
    write_json(args.output, report)
    return report["totals"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    score_parser = commands.add_parser("score")
    parity_parser = commands.add_parser("parity")
    for command in (score_parser, parity_parser):
        for name in ("corpus", "data-dir", "rfc-index"):
            command.add_argument("--" + name, type=Path, required=True)
    for name in ("input", "output"):
        score_parser.add_argument("--" + name, type=Path, required=True)
    score_parser.add_argument("--input-sha256", required=True)
    score_parser.add_argument("--private-output", type=Path)
    for name in ("acl-dir", "ranked-trace", "selections"):
        parity_parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "score":
            outputs = [
                path.resolve() for path in (args.output, args.private_output) if path
            ]
            if len(set(outputs)) != len(outputs) or any(
                path.exists() for path in outputs
            ):
                raise ValueError("Use distinct, new output paths")
        model, protected, context, index_digest = frozen_resources(args)
        if args.command == "score":
            result = score(args, model, protected, context, index_digest)
        else:
            result = parity(args, model, protected, context)
            if file_sha256(args.rfc_index) != index_digest:
                raise ValueError("RFC index changed during parity replay")
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(2, f"Clean-work probe failed: {error}\n")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
