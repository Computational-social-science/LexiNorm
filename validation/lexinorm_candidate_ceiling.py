"""Replay the ACL development candidate ceiling into a new private trace."""

import argparse
import json
from pathlib import Path

import lexinorm_acl_assessment as acl
import lexinorm_context_development as historical
from lexinorm_software_context import FLAGS, validate_environment
from lexinorm_spacing_factorial import apply_boundary_edits

from spelling_checker.checker import SpellingChecker

PRIOR_TRACE_SHA256 = "abf44dbe67e8b7ae5f84480ffb1a5a471e5ecd4b5ae847b39eea3e9f2c1fcecf"


def exact_reachable(text, target, edits):
    """Match the target using literal input and whole non-overlapping edits."""
    proposals = {}
    for start, end, replacement in edits:
        if not 0 <= start < end <= len(text):
            raise ValueError("Invalid candidate offsets")
        proposals.setdefault(start, []).append((end, replacement))

    # Each state records an original offset and a matched target prefix length.
    # All transitions advance the original offset, including empty replacements.
    reachable = [set() for _ in range(len(text) + 1)]
    reachable[0].add(0)
    for start, character in enumerate(text):
        for prefix in reachable[start]:
            if target.startswith(character, prefix):
                reachable[start + 1].add(prefix + 1)
            for end, replacement in proposals.get(start, ()):
                if target.startswith(replacement, prefix):
                    reachable[end].add(prefix + len(replacement))
    return len(target) in reachable[-1]


def run_side(text, target, checker, prior):
    """Retain all pre-arbitration proposals and replay the actual selection."""
    raw = []
    proposals = [*checker._join_candidates(text), *checker._split_candidates(text)]
    for start, end, replacement in proposals:
        _, edits = apply_boundary_edits(text, {start: (end, replacement)})
        raw.extend(edits)
    raw.sort()

    protected = sorted(checker._protected_spans(text))
    decisions = checker._nonoverlapping_boundary_edits(text, protected)
    boundary, selected = apply_boundary_edits(text, decisions)
    if (
        text != prior["input"]
        or selected != prior["edits"]
        or boundary != prior["boundary"]
    ):
        raise ValueError("Earlier spacing factorial boundary replay differs")
    if any(edit not in raw for edit in selected):
        raise ValueError("An accepted edit is missing from the raw candidates")

    joins = {}
    splits = {}
    for start, end, replacement in selected:
        change = replacement.count(" ") - text[start:end].count(" ")
        if change == -1:
            joins[start] = end, replacement
        elif change == 1:
            splits[start] = end, replacement
        else:
            raise ValueError("An accepted edit must add or remove exactly one space")

    return {
        "raw": raw,
        "selected": selected,
        "raw_exact": exact_reachable(text, target, raw),
        "selected_exact": exact_reachable(text, target, selected),
        "boundary": boundary,
        "joins": apply_boundary_edits(text, joins)[0],
        "splits": apply_boundary_edits(text, splits)[0],
    }


def build_trace(rows, data_dir, *, prior):
    """Run both sides of the frozen ACL development partition."""
    if prior["version"] != 1 or len(prior["rows"]) != len(rows):
        raise ValueError("Earlier spacing factorial trace version or row count differs")
    _, engine_hashes = validate_environment(data_dir)
    checker = SpellingChecker(data_dir, split_policy="unique", **FLAGS)
    outputs = []
    for index, ((corrupt, clean, source), record) in enumerate(
        zip(rows, prior["rows"], strict=True)
    ):
        if record["index"] != index or record["source"] != source:
            raise ValueError(
                f"Earlier spacing factorial row identity differs at {index}"
            )
        output = {"index": index, "source": source}
        for side, line in (("corrupt", corrupt), ("clean", clean)):
            try:
                output[side] = run_side(line, clean, checker, record[side])
            except ValueError as error:
                raise ValueError(f"{error} at row {index} ({side})") from error
        outputs.append(output)
    return {
        "version": 1,
        "rows": outputs,
        "engine_sha256": engine_hashes,
        "dictionary_sha256": historical.DICT_SHA,
    }


def run(args):
    if args.trace.exists():
        raise ValueError("Private trace path already exists")
    prior_raw = args.prior_trace.read_bytes()
    if acl.sha(prior_raw) != PRIOR_TRACE_SHA256:
        raise ValueError("Earlier spacing factorial trace SHA-256 differs")
    rows = acl.inputs(args.acl_dir)
    trace = build_trace(rows, args.data_dir, prior=json.loads(prior_raw))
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
        parser.exit(2, f"Candidate ceiling execution failed ({type(error).__name__})\n")
    print(json.dumps(summary, sort_keys=True))


if __name__ == "__main__":
    main()
