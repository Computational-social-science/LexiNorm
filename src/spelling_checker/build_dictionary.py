"""Build a space-delimited SymSpell unigram dictionary from an OEWN CSV."""

import argparse
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "spelling_checker"

from .config import get_data_path
from .dictionary_tools import read_frequencies, require_distinct_outputs, write_entries


def build_symspell_dictionary(
    csv_path: str, output_path: str, scale_factor: int = 1_000_000_000
) -> None:
    if scale_factor <= 0:
        raise ValueError("scale factor must be positive")
    require_distinct_outputs((csv_path,), (output_path,))
    words = {
        term: int(frequency * scale_factor)
        for term, frequency in read_frequencies(csv_path).items()
        if " " not in term
    }
    write_entries(output_path, words, " ")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", default="oewn_vocab_with_freq.csv")
    parser.add_argument("--out", default="my_symspell_dict.txt")
    parser.add_argument("--scale", type=int, default=1_000_000_000)
    args = parser.parse_args()
    try:
        build_symspell_dictionary(
            get_data_path(args.csv), get_data_path(args.out), args.scale
        )
    except (OSError, ValueError) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    main()
