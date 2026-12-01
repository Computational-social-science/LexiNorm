"""Replay four spacing-study arms and write a private row-level trace."""

import argparse
import json
from pathlib import Path

import lexinorm_acl_assessment as acl
import lexinorm_context_development as historical
from lexinorm_software_context import FLAGS, validate_environment

from spelling_checker.checker import SpellingChecker

PRIOR_TRACE_SHA256 = "c4b59718cf6769c1674ff834a2dfa013623efe581498cdc3bcf36430bf7a6683"
ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")


def apply_boundary_edits(text, decisions):
    """Apply the production decisions at original offsets with original case."""
    pieces = []
    edits = []
    cursor = 0
    for start, (end, replacement) in sorted(decisions.items()):
        if not cursor <= start < end <= len(text):
            raise ValueError("Invalid or overlapping boundary offsets")
        original = text[start:end].replace(" ", "")
        proposed = replacement.replace(" ", "")
        if proposed.translate(ASCII_LOWER) != original.translate(ASCII_LOWER):
            raise ValueError("Boundary decision changes a non-space character")
        characters = iter(original)
        retained = "".join(
            " " if character == " " else next(characters) for character in replacement
        )
        pieces.extend((text[cursor:start], retained))
        edits.append([start, end, retained])
        cursor = end
    pieces.append(text[cursor:])
    return "".join(pieces), edits


def run_side(text, spelling, combined):
    protected = sorted(combined._protected_spans(text))
    decisions = combined._nonoverlapping_boundary_edits(text, protected)
    boundary, edits = apply_boundary_edits(text, decisions)
    return {
        "input": text,
        "noop": text,
        "spelling": spelling.correct_text(text),
        "boundary": boundary,
        "combined": combined.correct_text(text),
        "edits": edits,
    }


def prior_unique_outputs(rows, prior):
    """Check old trace alignment before using its unique-arm text as an oracle."""
    if not isinstance(prior, list) or len(rows) != len(prior):
        raise ValueError("Historical trace row count differs")
    pairs = []
    for index, (row, record) in enumerate(zip(rows, prior, strict=True)):
        digest = acl.sha(
            json.dumps(row, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        )
        if record["row"] != index or record["input_sha256"] != digest:
            raise ValueError(f"Historical trace input differs at row {index}")
        pair = record["outputs"]["unique"]
        if (
            not isinstance(pair, list)
            or len(pair) != 2
            or any(not isinstance(text, str) for text in pair)
        ):
            raise ValueError(f"Invalid historical unique outputs at row {index}")
        pairs.append(pair)
    return pairs


def build_trace(rows, data_dir, *, prior_outputs=None):
    """Run the four arms on already frozen, aligned (corrupt, clean, source) rows."""
    rows = list(rows)
    prior = (
        prior_unique_outputs(rows, prior_outputs) if prior_outputs is not None else None
    )
    _, engine_hashes = validate_environment(data_dir)
    spelling = SpellingChecker(
        data_dir, experimental_join=False, experimental_split=False
    )
    combined = SpellingChecker(data_dir, split_policy="unique", **FLAGS)
    outputs = []
    for index, (corrupt, clean, source) in enumerate(rows):
        record = {"index": index, "source": source}
        for side_index, (side, line) in enumerate(
            (("corrupt", corrupt), ("clean", clean))
        ):
            result = run_side(line, spelling, combined)
            if prior is not None and result["combined"] != prior[index][side_index]:
                raise ValueError(
                    f"Historical combined output differs at row {index} ({side})"
                )
            record[side] = result
        outputs.append(record)
    return {
        "version": 1,
        "rows": outputs,
        "engine_sha256": engine_hashes,
        "dictionary_sha256": historical.DICT_SHA,
    }


def run(args):
    if args.trace.exists():
        raise ValueError("Private trace path already exists")
    rows = acl.inputs(args.acl_dir)
    raw_prior = args.prior_trace.read_bytes()
    if acl.sha(raw_prior) != PRIOR_TRACE_SHA256:
        raise ValueError("Historical ACL trace SHA-256 differs")
    trace = build_trace(rows, args.data_dir, prior_outputs=json.loads(raw_prior))
    trace.update(
        acl_reservation_sha256_lf=acl.RESERVATION_SHA,
        prior_trace_sha256=PRIOR_TRACE_SHA256,
    )
    raw = (json.dumps(trace, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
    with args.trace.open("xb") as stream:
        stream.write(raw)
    return {"rows": len(rows), "trace_sha256": acl.sha(raw)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("acl-dir", "data-dir", "prior-trace", "trace"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    try:
        summary = run(args)
    except (OSError, KeyError, ValueError, TypeError) as error:
        parser.exit(2, f"Spacing factorial execution failed ({type(error).__name__})\n")
    print(json.dumps(summary, sort_keys=True))


if __name__ == "__main__":
    main()
