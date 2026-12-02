"""Select frozen OCR gap candidates using contextual document frequencies."""

import argparse
import hashlib
import json
import string
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

import lexinorm_acl_assessment as acl
from lexinorm_line_evidence import (
    MATCHED_BUDGETS,
    RANKED_TRACE_SHA256,
    read_ranked_gap,
)
from lexinorm_rfc_context import read_freeze

from spelling_checker.boundary_context import BoundaryContext, BoundaryProvenance
from spelling_checker.gap_model import ScoredGap

RFC_FREEZE = Path(__file__).with_name("lexinorm-rfc-context-freeze.json")
ASCII_LETTERS = frozenset(string.ascii_letters)


def flank_evidence(text: str, gap: ScoredGap, context: BoundaryContext):
    """Get both state counts on a single flank of the original gap."""
    offset = gap.offset
    right_start = offset + gap.present
    if (
        not 0 < offset <= right_start < len(text)
        or text[offset:right_start] != (" " if gap.present else "")
        or text[offset - 1] not in ASCII_LETTERS
        or text[right_start] not in ASCII_LETTERS
    ):
        raise ValueError("Gap cannot toggle one ASCII space between letters")
    start, end = offset - 1, right_start + 1
    while start > 0 and text[start - 1] in ASCII_LETTERS:
        start -= 1
    while end < len(text) and text[end] in ASCII_LETTERS:
        end += 1
    left_word, right_word = text[start:offset], text[right_start:end]
    closed = text[:offset] + text[right_start:]
    evidence = context.evidence(closed, start, end - gap.present, left_word, right_word)
    flanks = [
        (name, flank)
        for name, flank in (("left", evidence.left), ("right", evidence.right))
        if flank is not None
    ]
    if not flanks:
        return None, 0, 0
    name, flank = max(flanks, key=lambda pair: max(pair[1].closed_df, pair[1].open_df))
    return name, flank.closed_df, flank.open_df


def evidence_tier(present: bool, closed_df: int, open_df: int) -> int:
    original, edited = (open_df, closed_df) if present else (closed_df, open_df)
    if edited >= 2 and edited > original:
        return 1
    if original >= 2 and original > edited:
        return -1
    return 0


def select_side(
    observed: Iterable[tuple[str, Iterable[ScoredGap]]],
    budget: int,
    context: BoundaryContext,
) -> dict:
    """Project observed inputs onto scored coordinates and matched arms."""
    if type(budget) is not int or budget <= 0:
        raise ValueError("Matched budget must be a positive integer")
    ranked = []
    for row, (text, gaps) in enumerate(observed):
        seen = set()
        for gap in gaps:
            if gap.offset in seen:
                raise ValueError(f"Duplicate offset on row {row}")
            seen.add(gap.offset)
            if gap.high_confidence:
                flank, closed_df, open_df = flank_evidence(text, gap, context)
                record = [row, gap.offset, flank, closed_df, open_df]
                tier = evidence_tier(gap.present, closed_df, open_df)
                ranked.append((gap.rank_key(row), tier, record))
    ranked.sort(key=lambda candidate: candidate[0])
    evidence = [record for _, _, record in ranked]
    feasible = len(ranked) >= budget
    result = {
        "requested": budget,
        "matched_feasible": feasible,
        "evidence": evidence,
        "local": [],
        "rfc": [],
        "allocation": [],
    }
    if feasible:
        local = [record[:2] for record in evidence]
        rfc = [
            record[:2]
            for _, _, record in sorted(ranked, key=lambda candidate: -candidate[1])[
                :budget
            ]
        ]
        multiplicity = Counter(row for row, _ in local)
        singleton_quota = sum(multiplicity[row] == 1 for row, _ in rfc)
        remaining = {True: singleton_quota, False: budget - singleton_quota}
        allocation = []
        for coordinate in local:
            singleton = multiplicity[coordinate[0]] == 1
            if remaining[singleton]:
                allocation.append(coordinate)
                remaining[singleton] -= 1
        if any(remaining.values()):
            raise ValueError("Matched allocation could not fill the RFC quotas")
        result.update(local=local[:budget], rfc=rfc, allocation=allocation)
    return result


def selection_payload(raw, acl_rows, context, index_digest):
    """Authenticate ranked input and pass only observable fields to each arm."""
    trace_digest = acl.sha(raw)
    if trace_digest != RANKED_TRACE_SHA256:
        raise ValueError("Frozen ranked trace SHA-256 differs")
    trace = json.loads(raw)
    if type(trace["version"]) is not int or trace["version"] != 1:
        raise ValueError("Unexpected ranked trace version")
    ranked_rows = trace["rows"]
    for index, (row, (_, _, source)) in enumerate(
        zip(ranked_rows, acl_rows, strict=True)
    ):
        if (
            type(row["index"]) is not int
            or row["index"] != index
            or row["source"] != source
        ):
            raise ValueError("Ranked trace row identity differs")
    sides = {}
    for column, side in enumerate(("corrupt", "clean")):
        observed = (
            (
                row[column],
                (read_ranked_gap(gap) for gap in ranked[side]["gaps"]),
            )
            for row, ranked in zip(acl_rows, ranked_rows, strict=True)
        )
        sides[side] = select_side(observed, MATCHED_BUDGETS[side], context)
    return {
        "version": 1,
        "ranked_trace_sha256": trace_digest,
        "rfc_index_sha256": index_digest,
        "sides": sides,
    }


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run(acl_dir: Path, ranked_trace: Path, rfc_index: Path, output: Path) -> dict:
    """Authenticate the exact index and write a new private selection witness."""
    freeze = read_freeze(RFC_FREEZE.read_bytes())
    index_digest = file_sha256(rfc_index)
    if index_digest != freeze["context_index_sha256"]:
        raise ValueError("Frozen RFC index SHA-256 differs")
    context = BoundaryContext(rfc_index)
    if context.provenance != BoundaryProvenance(
        freeze["corpus_sha256"], freeze["input_documents"], freeze["unique_documents"]
    ):
        raise ValueError("Frozen RFC context provenance differs")
    result = selection_payload(
        ranked_trace.read_bytes(), acl.inputs(acl_dir), context, index_digest
    )
    if file_sha256(rfc_index) != index_digest:
        raise ValueError("RFC index changed during selection")
    encoded = (json.dumps(result, sort_keys=True) + "\n").encode("utf-8")
    with output.open("xb") as destination:
        destination.write(encoded)
    return {
        "selection_sha256": acl.sha(encoded),
        "matched_feasible": {
            side: result["matched_feasible"] for side, result in result["sides"].items()
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("acl-dir", "ranked-trace", "rfc-index", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    try:
        summary = run(args.acl_dir, args.ranked_trace, args.rfc_index, args.output)
    except (KeyError, OSError, TypeError, ValueError) as error:
        parser.exit(2, f"RFC gap selection failed ({type(error).__name__})\n")
    print(json.dumps(summary, sort_keys=True))


if __name__ == "__main__":
    main()
