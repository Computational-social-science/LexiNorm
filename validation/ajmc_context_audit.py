"""Independently reconstruct each arm in the AjMC line-context comparison."""

import json
import re

if __package__:
    from .verify_ajmc_span_locator import anchor_pair, page_index, search, tokens
else:
    from verify_ajmc_span_locator import anchor_pair, page_index, search, tokens

LINE_NUMBER = re.compile(r"(.+)_([0-9]+)")
ARMS = ("baseline", "crossline", "right_only")


def lexical_positions(spans):
    """Project lexical slots to the raw token indices used for interval widths."""
    return [
        index
        for index, (token, _, _) in enumerate(spans)
        if any(char.isalnum() for char in token)
    ]


def flanks(spans, start, end):
    """Extract the last lexical token to the left and the first three to the right."""
    if start >= end:
        return None
    if start not in {lo for _, lo, _ in spans} or end not in {hi for _, _, hi in spans}:
        return None
    lexical = [spans[index] for index in lexical_positions(spans)]
    before = next((word for word, _, hi in reversed(lexical) if hi <= start), None)
    after = tuple(word for word, lo, _ in lexical if lo >= end)
    return (before, after[:3]) if before is not None and len(after) >= 3 else None


def fallback_hits(right, lines, references):
    """Search lexical right triples and infer the preceding line-initial interval."""
    for name in sorted(lines):
        if LINE_NUMBER.fullmatch(name) is None:
            continue
        spans = references[name][1]
        positions = lexical_positions(spans)
        for first in range(1, len(positions) - 2):
            observed = tuple(spans[index][0] for index in positions[first : first + 3])
            if observed != right:
                continue
            raw_end = positions[first - 1]
            following = spans[raw_end + 1]
            if following[:2] == (".", spans[raw_end][2]):
                raw_end += 1
            if raw_end < 8:
                yield {"line": name, "start": spans[0][1], "end": spans[raw_end][2]}


def numeric_lines(references):
    names = {}
    for name in references:
        match = LINE_NUMBER.fullmatch(name)
        if match is None:
            continue
        key = match[1], int(match[2])
        if key in names:
            raise ValueError("Multiple line identifiers share a numeric position")
        names[key] = name
    return names


def support_from_previous(name, left, references, names):
    match = LINE_NUMBER.fullmatch(name)
    if match is None:
        return False
    previous = names.get((match[1], int(match[2]) - 1))
    if previous is None:
        return False
    spans = references[previous][1]
    slots = lexical_positions(spans)
    return bool(slots and spans[slots[-1]][0] == left)


def summarize_hits(hits, lines):
    reading = None
    status = {0: "no_match", 1: "unique"}.get(len(hits), "ambiguous")
    if status == "unique":
        hit = hits[0]
        reading = lines[hit["line"]][hit["start"] : hit["end"]]
    return {"status": status, "candidates": hits, "reading": reading}


def independent_arms(passage, start, end, lines):
    """Reconstruct all three outcomes from source and manual text."""
    source = tuple(tokens(passage))
    references = page_index(lines)
    baseline = search(anchor_pair(source, start, end), references)
    source_flanks = flanks(source, start, end)
    if baseline["status"] in ("unique", "ambiguous") or source_flanks is None:
        return dict.fromkeys(ARMS, baseline)
    left, right = source_flanks
    names = numeric_lines(references)
    right_hits = list(fallback_hits(right, lines, references))
    cross_hits = [
        hit
        for hit in right_hits
        if support_from_previous(hit["line"], left, references, names)
    ]
    return {
        "baseline": baseline,
        "crossline": summarize_hits(cross_hits, lines),
        "right_only": summarize_hits(right_hits, lines),
    }


def audit_arms(passage, start, end, lines, outputs):
    """Reject missing arms and every status, reading, or coordinate mismatch."""
    expected = independent_arms(passage, start, end, lines)
    if outputs.keys() != expected.keys():
        raise ValueError("Missing or unexpected line-context comparison arm")
    for arm, result in expected.items():
        # JSON equality also distinguishes booleans and floats from integer offsets.
        if json.dumps(outputs[arm], sort_keys=True) != json.dumps(
            result, sort_keys=True
        ):
            raise ValueError(f"Independent line-context recount differs for {arm}")
    return expected
