"""Build runtime pipe-delimited dictionaries from OEWN and existing frequencies."""

import argparse
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "spelling_checker"

from .config import get_data_path
from .dictionary_tools import read_frequencies, require_distinct_outputs, write_entries

SCALE = 1_000_000_000
FUNCTION_WORDS = {
    "the": 1.5,
    "of": 1,
    "and": 1,
    "to": 1,
    "a": 0.8,
    "in": 0.8,
    "for": 0.6,
    "is": 0.6,
    "on": 0.6,
    "that": 0.6,
    "by": 0.5,
    "this": 0.5,
    "with": 0.5,
    "i": 0.5,
    "you": 0.5,
    "it": 0.5,
    "not": 0.5,
    "or": 0.5,
    "be": 0.5,
    "are": 0.5,
}


def _read_existing(path: str) -> dict[str, int]:
    source = Path(path)
    for encoding in ("utf-8-sig", "latin-1"):
        entries = {}
        try:
            with source.open(encoding=encoding) as stream:
                for line in stream:
                    columns = line.split()
                    if len(columns) < 2:
                        continue
                    word, count = columns[:2]
                    try:
                        entries[word] = int(count)
                    except ValueError:
                        continue
            return entries
        except UnicodeDecodeError:
            continue
    return {}


def improve_dictionary(
    oewn_csv_path: str, existing_txt_path: str, output_unigram: str, output_bigram: str
) -> None:
    require_distinct_outputs(
        (oewn_csv_path, existing_txt_path), (output_unigram, output_bigram)
    )
    frequencies = read_frequencies(oewn_csv_path)
    unigrams = {
        term: int(freq * SCALE) for term, freq in frequencies.items() if " " not in term
    }
    phrases = {
        term: int(freq * SCALE * 1000)
        for term, freq in frequencies.items()
        if " " in term
    }

    largest = max(unigrams.values(), default=0)
    existing = _read_existing(existing_txt_path)
    existing.update(unigrams)
    for word, multiplier in FUNCTION_WORDS.items():
        count = int(largest * multiplier)
        title = word.capitalize()
        existing[word] = max(count, existing.get(word, 0))
        existing[title] = max(count // 5, existing.get(title, 0))
    existing.update(phrases)
    write_entries(output_unigram, existing, "|")
    write_entries(output_bigram, phrases, "|")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", default="oewn_vocab_with_freq.csv")
    parser.add_argument("--existing", default="symspell_freq_dict.txt")
    parser.add_argument("--out-unigram", default="improved_symspell_dict.txt")
    parser.add_argument("--out-bigram", default="improved_bigram_dict.txt")
    args = parser.parse_args()
    try:
        improve_dictionary(
            get_data_path(args.csv),
            get_data_path(args.existing),
            get_data_path(args.out_unigram),
            get_data_path(args.out_bigram),
        )
    except (OSError, ValueError) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    main()
