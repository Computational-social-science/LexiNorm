"""Offline English spelling correction with optional custom dictionaries."""

import re
from collections import deque
from functools import lru_cache
from importlib.resources import files
from itertools import pairwise
from pathlib import Path
from typing import Callable, Iterable, Optional
from unicodedata import category

from symspellpy import SymSpell, Verbosity

from .boundary_context import BoundaryContext
from .config import DataDir, selected_data_dir

WORD = re.compile(r"\w+(?:['’]\w+)*")
ENGLISH_WORD = re.compile(r"[a-zA-Z]+(?:['’][a-zA-Z]+)*")
LOWERCASE_WORD = re.compile(r"[a-z]+")
MIN_SPLIT_PART = 4
VERBATIM = re.compile(r"(?:https?://|www\.)[^\s]+|[\w.+-]+@[\w.-]+\.\w+", re.I)
NEARBY = re.compile(r"[^\S\r\n]+")

UNIGRAM_FILE = "improved_symspell_dict.txt"
BIGRAM_FILE = "improved_bigram_dict.txt"
BUNDLED_UNIGRAM = "frequency_dictionary_en_82_765.txt"
SPLIT_POLICIES = ("unique", "compound-guard", "positive-phrase", "context-guard")


class DictionaryError(ValueError):
    """A required dictionary is missing, unreadable, or malformed."""


@lru_cache(maxsize=1)
def _bundled_words() -> frozenset[str]:
    unigram = files("symspellpy").joinpath(BUNDLED_UNIGRAM)
    try:
        with unigram.open(encoding="utf-8") as stream:
            words = frozenset(
                line.split(maxsplit=1)[0] for line in stream if line.strip()
            )
    except (OSError, UnicodeError) as error:
        raise DictionaryError(f"{unigram}: could not load compound guard") from error
    if not words:
        raise DictionaryError(
            f"{unigram}: compound guard requires a nonempty dictionary"
        )
    return words


def _pipe_entries(path: Path) -> Iterable[tuple[str, int]]:
    try:
        with path.open(encoding="utf-8-sig") as stream:
            for line_number, line in enumerate(stream, 1):
                if not line.strip():
                    continue
                term, _, raw_count = line.strip().partition("|")
                try:
                    count = int(raw_count)
                except ValueError:
                    count = -1
                if not term.strip() or not 0 <= count <= 2**63 - 1:
                    raise DictionaryError(
                        f"{path}:{line_number}: expected term|nonnegative count"
                    )
                if count:
                    yield " ".join(term.lower().replace("’", "'").split()), count
    except (OSError, UnicodeError) as error:
        raise DictionaryError(f"{path}: {error}") from error


def _whitelist(data_dir: Optional[Path]) -> set[str]:
    bundled = (
        files(__package__ or "spelling_checker")
        .joinpath("whitelist.txt")
        .read_text(encoding="utf-8-sig")
    )
    entries = bundled.splitlines()
    if data_dir is not None:
        custom = data_dir / "whitelist.txt"
        try:
            entries.extend(custom.read_text(encoding="utf-8-sig").splitlines())
        except FileNotFoundError:
            pass
        except (OSError, UnicodeError) as error:
            raise DictionaryError(f"{custom}: {error}") from error
    return {word.strip().lower() for word in entries if word.strip()}


def _case_like(source: str, candidate: str) -> str:
    if source.isupper():
        return candidate.upper()
    return candidate.capitalize() if source.istitle() else candidate


def _is_editable(word: str) -> bool:
    return bool(
        len(word) >= 3
        and ENGLISH_WORD.fullmatch(word)
        and (word.islower() or word.istitle() or word.isupper())
    )


class SpellingChecker:
    """Correct English text while preserving the original layout."""

    def __init__(
        self,
        data_dir: Optional[DataDir] = None,
        *,
        experimental_join: bool = False,
        experimental_split: bool = False,
        split_policy: str = "unique",
        context_index: Optional[DataDir] = None,
    ):
        if split_policy not in SPLIT_POLICIES:
            raise ValueError(f"split_policy must be one of {', '.join(SPLIT_POLICIES)}")
        if split_policy != "unique" and not experimental_split:
            raise ValueError(
                "non-default split_policy requires experimental_split=True"
            )
        if split_policy == "context-guard" and context_index is None:
            raise ValueError("context-guard requires context_index")
        if context_index is not None and split_policy != "context-guard":
            raise ValueError("context_index requires split_policy='context-guard'")
        self.data_dir = selected_data_dir(data_dir)
        self._experimental_join = experimental_join
        self._experimental_split = experimental_split
        if experimental_join and self.data_dir is None:
            raise DictionaryError(
                "experimental join requires custom unigram and bigram dictionaries"
            )
        if experimental_split and self.data_dir is None:
            raise DictionaryError(
                "experimental split requires a custom unigram dictionary"
            )
        self.sym_spell = SymSpell(max_dictionary_edit_distance=2, prefix_length=7)
        self._phrases: dict[tuple[str, ...], dict[str, int]] = {}
        self._longest_prefix = 0
        if self.data_dir is None:
            unigram = files("symspellpy").joinpath(BUNDLED_UNIGRAM)
            with unigram.open(encoding="utf-8") as stream:
                self.sym_spell.load_dictionary(stream, term_index=0, count_index=1)
        else:
            self._load_custom(self.data_dir)
        self._max_split_part = (
            max(map(len, self.sym_spell.words)) if experimental_split else 0
        )
        self._split_policy = split_policy
        self._compound_words = (
            _bundled_words() if split_policy == "compound-guard" else frozenset()
        )
        self._boundary_context = (
            BoundaryContext(Path(context_index).expanduser())
            if context_index is not None
            else None
        )
        whitelist = _whitelist(self.data_dir)
        names = (
            r"[^\S\r\n]+".join(re.escape(part) for part in entry.split())
            for entry in sorted(whitelist, key=lambda entry: (-len(entry), entry))
        )
        self._protected_names = re.compile(
            r"(?<!\w)(?:" + "|".join(names) + r")(?!\w)", re.I
        )

    def _load_custom(self, data_dir: Path) -> None:
        unigram = data_dir / UNIGRAM_FILE
        for term, count in _pipe_entries(unigram):
            if " " in term:
                self._add_phrase(term, count)
            else:
                self.sym_spell.create_dictionary_entry(term, count)
        if not self.sym_spell.words:
            raise DictionaryError(f"{unigram}: expected at least one unigram")
        bigram = data_dir / BIGRAM_FILE
        loaded_bigram = False
        if bigram.exists():
            for term, count in _pipe_entries(bigram):
                if " " not in term:
                    raise DictionaryError(f"{bigram}: expected a multiword term")
                if self._add_phrase(term, count) and term.count(" ") == 1:
                    loaded_bigram = True
        if self._experimental_join and not loaded_bigram:
            raise DictionaryError(
                f"{bigram}: experimental join requires at least one positive English bigram"
            )

    def _add_phrase(self, term: str, count: int) -> bool:
        parts = term.split()
        if not all(ENGLISH_WORD.fullmatch(part) for part in parts):
            return False
        prefix, last = tuple(parts[:-1]), parts[-1]
        self._longest_prefix = max(self._longest_prefix, len(prefix))
        options = self._phrases.setdefault(prefix, {})
        options[last] = max(options.get(last, 0), count)
        return True

    def _protected_spans(self, text: str) -> list[tuple[int, int]]:
        return [match.span() for match in self._protected_names.finditer(text)] + [
            match.span() for match in VERBATIM.finditer(text)
        ]

    def _join_candidates(self, text: str) -> Iterable[tuple[int, int, str]]:
        """Yield eligible original character offsets [start, end) before arbitration."""
        return self._eligible_joins(text, sorted(self._protected_spans(text)))

    def _eligible_joins(
        self, text: str, protected: list[tuple[int, int]]
    ) -> Iterable[tuple[int, int, str]]:
        if not self._experimental_join:
            return
        protection_index = 0
        words = self.sym_spell.words
        for left, right in pairwise(WORD.finditer(text)):
            first, second = left.group(), right.group()
            start, end = left.start(), right.end()
            if not (
                text[left.end() : right.start()] == " "
                and LOWERCASE_WORD.fullmatch(first)
                and LOWERCASE_WORD.fullmatch(second)
                and not (start > 0 and category(text[start - 1]).startswith("M"))
                and not (end < len(text) and category(text[end]).startswith("M"))
            ):
                continue
            while (
                protection_index < len(protected)
                and protected[protection_index][1] <= start
            ):
                protection_index += 1
            if (
                protection_index < len(protected)
                and protected[protection_index][0] < end
            ):
                continue
            joined = first + second
            if (
                (first in words) != (second in words)
                and joined in words
                and second not in self._phrases.get((first,), {})
            ):
                yield start, end, joined

    def _split_candidates(self, text: str) -> Iterable[tuple[int, int, str]]:
        """Yield structural split proposals before overlap and policy vetoes."""
        return self._eligible_splits(text, sorted(self._protected_spans(text)))

    def _eligible_splits(
        self, text: str, protected: list[tuple[int, int]]
    ) -> Iterable[tuple[int, int, str]]:
        if not self._experimental_split:
            return
        protection_index = 0
        words = self.sym_spell.words
        for match in WORD.finditer(text):
            word = match.group()
            start, end = match.span()
            if (
                len(word) < 2 * MIN_SPLIT_PART
                or len(word) > 2 * self._max_split_part
                or word in words
                or not LOWERCASE_WORD.fullmatch(word)
                or (start > 0 and category(text[start - 1]).startswith("M"))
                or (end < len(text) and category(text[end]).startswith("M"))
            ):
                continue
            while (
                protection_index < len(protected)
                and protected[protection_index][1] <= start
            ):
                protection_index += 1
            if (
                protection_index < len(protected)
                and protected[protection_index][0] < end
            ):
                continue
            first_cut = max(MIN_SPLIT_PART, len(word) - self._max_split_part)
            last_cut = min(self._max_split_part, len(word) - MIN_SPLIT_PART)
            for cut in range(first_cut, last_cut + 1):
                first, second = word[:cut], word[cut:]
                if first in words and second in words:
                    yield start, end, f"{first} {second}"

    def _allows_boundary_edit(
        self, text: str, start: int, end: int, replacement: str
    ) -> bool:
        first, separator, second = replacement.partition(" ")
        if not separator:
            return True
        if self._split_policy == "compound-guard":
            return text[start:end] not in self._compound_words
        if self._split_policy == "positive-phrase":
            return self._phrases.get((first,), {}).get(second, 0) > 0
        if self._boundary_context is not None:
            return not self._boundary_context.veto(text, start, end, first, second)
        return True

    def _nonoverlapping_boundary_edits(
        self, text: str, protected: list[tuple[int, int]]
    ) -> dict[int, tuple[int, str]]:
        proposals = sorted(
            [
                *self._eligible_joins(text, protected),
                *self._eligible_splits(text, protected),
            ]
        )
        edits = {}
        furthest_end = 0
        for index, (start, end, replacement) in enumerate(proposals):
            if furthest_end <= start and (
                index + 1 == len(proposals) or end <= proposals[index + 1][0]
            ):
                # Only veto a split after resolving overlaps among all proposals.
                # A veto preserves the legacy overlap decisions for other edits.
                if self._allows_boundary_edit(text, start, end, replacement):
                    edits[start] = end, replacement
            furthest_end = max(furthest_end, end)
        return edits

    def _best_word(self, word: str) -> str:
        # In running text a two-edit guess is noisy for short words.
        limit = 2 if len(word) >= 6 else 1
        suggestions = self.sym_spell.lookup(
            word, Verbosity.CLOSEST, max_edit_distance=limit
        )
        if not suggestions:
            return word
        return min(suggestions, key=lambda item: (-item.count, item.term)).term

    def _phrase_word(self, previous: tuple[str, ...], source: str) -> Optional[str]:
        normalized = tuple(word.lower().replace("’", "'") for word in previous)
        word = source.lower().replace("’", "'")
        options = [
            (index, choices)
            for index in range(len(previous))
            if (choices := self._phrases.get(normalized[index:])) is not None
        ]
        if any(word in choices for _, choices in options):
            return word
        current_count = self.sym_spell.words.get(word, 0)
        if current_count:
            options = [
                (index, choices)
                for index, choices in options
                if source.istitle() and all(term.istitle() for term in previous[index:])
            ]
        if not options:
            return None
        suggestions = self.sym_spell.lookup(word, Verbosity.ALL, max_edit_distance=1)
        for _, choices in options:
            matches = [
                item.term
                for item in suggestions
                if item.term in choices
                and item.count >= 10 * current_count
                and choices[item.term] >= 10 * current_count
            ]
            if matches:
                return min(matches, key=lambda term: (-choices[term], term))
        return None

    def _correct(
        self,
        text: str,
        protected: Iterable[tuple[int, int]] = (),
        choose: Optional[Callable[[str, int, int, str, str], str]] = None,
    ) -> str:
        spans = sorted([*protected] + self._protected_spans(text))
        boundary_edits = (
            self._nonoverlapping_boundary_edits(text, spans)
            if self._experimental_join or self._experimental_split
            else {}
        )
        pieces = []
        cursor = 0
        span_index = 0
        previous: deque[str] = deque(maxlen=self._longest_prefix)
        matches = WORD.finditer(text)
        for match in matches:
            start, end = match.span()
            word = match.group()
            pieces.append(text[cursor:start])
            while span_index < len(spans) and spans[span_index][1] <= start:
                span_index += 1
            overlaps = span_index < len(spans) and spans[span_index][0] < end
            if not NEARBY.fullmatch(text[cursor:start]):
                previous.clear()
            if start in boundary_edits:
                boundary_end, replacement = boundary_edits[start]
                pieces.append(replacement)
                if boundary_end > end:
                    next(matches)
                end = boundary_end
                previous.clear()
            elif overlaps or not _is_editable(word):
                pieces.append(word)
                previous.clear()
            else:
                normalized = word.lower().replace("’", "'")
                phrase_word = (
                    self._phrase_word(tuple(previous), word) if previous else None
                )
                candidate = phrase_word or self._best_word(normalized)
                if (
                    choose is not None
                    and phrase_word is None
                    and normalized not in self.sym_spell.words
                ):
                    candidate = choose(text, start, end, normalized, candidate)
                if candidate != normalized:
                    replacement = _case_like(word, candidate)
                    if "’" in word:
                        replacement = replacement.replace("'", "’")
                    pieces.append(replacement)
                else:
                    pieces.append(word)
                previous.append(word)
            cursor = end
        pieces.append(text[cursor:])
        return "".join(pieces)

    def correct_text(self, text: str) -> str:
        return self._correct(text)


def check_spelling() -> None:
    """Retain the old callable demo entry point."""
    from .main import main

    main([])
