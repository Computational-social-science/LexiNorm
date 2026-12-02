"""Locate a concealed mention at the start of a numbered AjMC line."""

import re

if __package__:
    from .ajmc_span_locator import TOKEN, anchors, locate
else:
    from ajmc_span_locator import TOKEN, anchors, locate

LINE_NUMBER = re.compile(r"(.+)_([0-9]+)")
ARM_NAMES = ("baseline", "crossline", "right_only")


def text_bearing(token):
    return any(char.isalnum() for char in token.group())


def contexts(passage, start, end):
    """Project the source offsets to four raw and four text-bearing anchors."""
    tokens = list(TOKEN.finditer(passage))
    baseline = anchors(tokens, start, end)
    before = []
    after = []
    has_start = has_end = False
    for token in tokens:
        has_start |= token.start() == start
        has_end |= token.end() == end
        if token.end() <= start and text_bearing(token):
            before.append(token.group())
        elif token.start() >= end and text_bearing(token):
            after.append(token.group())
    if start < end and has_start and has_end and before and len(after) >= 3:
        return baseline, (before[-1], tuple(after[:3]))
    return baseline, None


def indexed_lines(lines):
    result = {}
    for line, body in sorted(lines.items()):
        identity = LINE_NUMBER.fullmatch(line)
        if identity is None:
            continue
        ordinal = (identity[1], int(identity[2]))
        if ordinal in result:
            raise ValueError(f"Repeated numeric line identifier: {line}")
        raw = list(TOKEN.finditer(body))
        positions = [index for index, token in enumerate(raw) if text_bearing(token)]
        result[ordinal] = (line, raw, positions)
    return result


def right_matches(context, lines):
    """Yield intervals with a right match and a flag for the previous-line match."""
    left, right = context
    indexed = indexed_lines(lines)
    for (page, number), (line, tokens, positions) in indexed.items():
        previous = indexed.get((page, number - 1))
        left_matches = bool(
            previous and previous[2] and previous[1][previous[2][-1]].group() == left
        )
        text = tuple(tokens[index].group() for index in positions)
        for first_right in range(1, len(text) - len(right) + 1):
            last_focal = positions[first_right - 1]
            first_anchor = positions[first_right]
            period = last_focal + 1
            if (
                period < first_anchor
                and tokens[period].group() == "."
                and tokens[period].start() == tokens[last_focal].end()
            ):
                last_focal = period
            if last_focal >= 8 or text[first_right : first_right + len(right)] != right:
                continue
            yield {
                "line": line,
                "start": tokens[0].start(),
                "end": tokens[last_focal].end(),
            }, left_matches


def contextual_candidates(context, lines, *, require_previous):
    """Enumerate fallback intervals for a qualified lexical context."""
    if context is None:
        return []
    return [
        interval
        for interval, has_left in right_matches(context, lines)
        if has_left or not require_previous
    ]


def outcome(candidates, lines):
    if len(candidates) == 1:
        match = candidates[0]
        return {
            "status": "unique",
            "candidates": candidates,
            "reading": lines[match["line"]][match["start"] : match["end"]],
        }
    return {
        "status": "ambiguous" if candidates else "no_match",
        "candidates": candidates,
        "reading": None,
    }


def search_all(passage, start, end, lines):
    """Compare both fallbacks with the frozen same-line rule on one page."""
    same_line, cross_line = contexts(passage, start, end)
    baseline = locate(same_line, lines)
    if baseline["status"] in ("unique", "ambiguous") or cross_line is None:
        return dict.fromkeys(ARM_NAMES, baseline)
    matches = list(right_matches(cross_line, lines))
    return {
        "baseline": baseline,
        "crossline": outcome([item for item, has_left in matches if has_left], lines),
        "right_only": outcome([item for item, _ in matches], lines),
    }
