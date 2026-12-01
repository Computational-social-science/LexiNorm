"""Experimental, reference-blind spacing scores for ASCII letter chains."""

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from fractions import Fraction
from itertools import pairwise

_CHAIN = re.compile(r"[A-Za-z]+(?: [A-Za-z]+)*")
_RADII = (3, 2, 1)
_MAX_RADIUS = _RADII[0]
_MIN_SUPPORT = 8
_HIGH_CONFIDENCE_ODDS = 19

ProtectedSpan = tuple[int, int]


@dataclass(frozen=True, slots=True)
class Gap:
    """Source offset immediately after the left letter and whether a space is there."""

    offset: int
    present: bool


@dataclass(frozen=True, slots=True)
class ScoredGap:
    """Occurrence counts at the widest supported radius (zero if unsupported)."""

    gap: Gap
    radius: int
    present_count: int
    absent_count: int

    @property
    def offset(self) -> int:
        return self.gap.offset

    @property
    def present(self) -> bool:
        return self.gap.present

    @property
    def support(self) -> int:
        return self.present_count + self.absent_count

    @property
    def odds(self) -> Fraction:
        """Return the exact smoothed odds of the opposite state versus this state."""
        if self.present:
            return Fraction(self.absent_count + 1, self.present_count + 1)
        return Fraction(self.present_count + 1, self.absent_count + 1)

    @property
    def high_confidence(self) -> bool:
        return self.radius > 0 and self.odds >= _HIGH_CONFIDENCE_ODDS

    def rank_key(self, row_index: int = 0) -> tuple[Fraction, int, int, int, int]:
        """Return an ascending sort key usable within a row or across rows."""
        return -self.odds, -self.support, -self.radius, row_index, self.offset


def _gap_contexts(
    text: str, protected_spans: Iterable[ProtectedSpan] = ()
) -> Iterator[tuple[Gap, str, int]]:
    spans = []
    for start, end in protected_spans:
        if (
            type(start) is not int
            or type(end) is not int
            or not 0 <= start <= end <= len(text)
        ):
            raise ValueError(f"Invalid protected span: {(start, end)}")
        if start != end:
            spans.append((start, end))
    span_iterator = iter(sorted(spans))
    span = next(span_iterator, None)

    for match in _CHAIN.finditer(text):
        letters = [
            index for index in range(match.start(), match.end()) if text[index] != " "
        ]
        padded = (
            "^" * _MAX_RADIUS + match[0].replace(" ", "").lower() + "$" * _MAX_RADIUS
        )
        for split, (left, right) in enumerate(pairwise(letters), start=1):
            while span is not None and span[1] <= left:
                span = next(span_iterator, None)
            if span is not None and span[0] <= right:
                continue
            offset = left + 1
            yield Gap(offset, right > offset), padded, split + _MAX_RADIUS


def eligible_gaps(
    text: str, protected_spans: Iterable[ProtectedSpan] = ()
) -> Iterator[Gap]:
    """Yield gaps in source order, excluding pairs that touch a protected span.

    Protected spans use half-open Python character offsets. Each gap covers both
    neighboring letters and the single space between them, if present.
    """
    for gap, _, _ in _gap_contexts(text, protected_spans):
        yield gap


class GapModel:
    """Occurrence-based experimental scorer trained on source strings."""

    def __init__(self, counts: dict[str, tuple[int, int]]) -> None:
        self._counts = counts

    @classmethod
    def fit(cls, texts: Iterable[str]) -> "GapModel":
        """Pool present and absent occurrences across all gaps in the training strings."""
        counts: dict[str, tuple[int, int]] = {}
        for text in texts:
            for gap, context, split in _gap_contexts(text):
                for radius in _RADII:
                    key = context[split - radius : split + radius]
                    present, absent = counts.get(key, (0, 0))
                    counts[key] = present + gap.present, absent + (not gap.present)
        return cls(counts)

    def rank(
        self, text: str, protected_spans: Iterable[ProtectedSpan] = ()
    ) -> list[ScoredGap]:
        """Rank every eligible gap using the original chain for context.

        Protected spans exclude edits. Unsupported keys receive neutral scores.
        """
        scored = []
        for gap, context, split in _gap_contexts(text, protected_spans):
            for radius in _RADII:
                key = context[split - radius : split + radius]
                present, absent = self._counts.get(key, (0, 0))
                if present + absent >= _MIN_SUPPORT:
                    scored.append(ScoredGap(gap, radius, present, absent))
                    break
            else:
                scored.append(ScoredGap(gap, 0, 0, 0))
        return sorted(scored, key=ScoredGap.rank_key)


def apply_gaps(
    text: str, gaps: Iterable[Gap], protected_spans: Iterable[ProtectedSpan] = ()
) -> str:
    """Toggle distinct eligible gaps simultaneously at their original offsets.

    Raises ValueError for duplicate offsets, ineligible gaps or stale space states.
    """
    observed = {gap.offset: gap.present for gap in eligible_gaps(text, protected_spans)}
    selected = {}
    for gap in gaps:
        if (
            type(gap.offset) is not int
            or gap.offset not in observed
            or observed[gap.offset] is not gap.present
        ):
            raise ValueError(f"Ineligible gap or incorrect space state: {gap}")
        if gap.offset in selected:
            raise ValueError(f"Duplicate gap offset: {gap.offset}")
        selected[gap.offset] = gap.present

    parts: list[str] = []
    cursor = 0
    for offset, present in sorted(selected.items()):
        parts.extend((text[cursor:offset], "" if present else " "))
        cursor = offset + present
    parts.append(text[cursor:])
    return "".join(parts)
