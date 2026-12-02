"""Project selected AjMC intervals with reference-blind boundary rules."""

if __package__:
    from .ajmc_context_locator import text_bearing
    from .ajmc_span_locator import TOKEN
else:
    from ajmc_context_locator import text_bearing
    from ajmc_span_locator import TOKEN


def interval_tokens(line, lo, hi):
    if type(lo) is not int or type(hi) is not int or not 0 <= lo < hi <= len(line):
        raise ValueError("Invalid candidate interval")
    spans = [
        token
        for token in TOKEN.finditer(line)
        if token.end() > lo and token.start() < hi
    ]
    if not spans or (spans[0].start(), spans[-1].end()) != (lo, hi):
        raise ValueError("Candidate interval does not align with token boundaries")
    return spans


def last_lexical(line, lo, hi):
    """Keep the last lexical token and any punctuation before the original end."""
    spans = interval_tokens(line, lo, hi)
    last = next((token for token in reversed(spans) if text_bearing(token)), None)
    return (last.start(), hi) if last is not None else (lo, hi)


def trim(before, line, lo, hi):
    """Remove the longest candidate prefix witnessed by the masked left flank."""
    spans = interval_tokens(line, lo, hi)
    lexical = [i for i, token in enumerate(spans) if text_bearing(token)]
    if len(lexical) < 2:
        return lo, hi
    source = tuple(token.group() for token in TOKEN.finditer(before))
    candidate = tuple(token.group() for token in spans)
    for n in range(min(lexical[-1], len(source)), lexical[0], -1):
        if candidate[:n] == source[-n:]:
            return spans[n].start(), hi
    return lo, hi
