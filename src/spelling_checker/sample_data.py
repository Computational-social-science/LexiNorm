"""Generate small local fixtures without replacing existing files."""

import csv
import sys
from pathlib import Path
from typing import Iterable

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "spelling_checker"

from .config import get_data_path


def _new_rows(filename: str, rows: Iterable[Iterable[str]], delimiter: str) -> str:
    path = Path(get_data_path(filename))
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8", newline="") as stream:
            csv.writer(stream, delimiter=delimiter, lineterminator="\n").writerows(rows)
    except FileExistsError:
        if not path.is_file():
            raise
    return str(path)


def generate_sample_csv(filename: str = "oewn_vocab_with_freq.csv") -> str:
    return _new_rows(
        filename,
        (
            ("lemma", "frequency_decimal"),
            ("the", "0.08167"),
            ("of", "0.06749"),
            ("and", "0.06024"),
            ("united states", "0.0005"),
            ("government", "0.0004"),
            ("phthisis", "0.00001"),
            ("iphone", "0.0002"),
        ),
        ",",
    )


def generate_existing_symspell_dict(filename: str = "symspell_freq_dict.txt") -> str:
    return _new_rows(
        filename,
        (
            ("the", "81670000"),
            ("of", "67490000"),
            ("and", "60240000"),
            ("united", "500"),
            ("states", "400"),
        ),
        " ",
    )


def generate_whitelist(filename: str = "whitelist.txt") -> str:
    return _new_rows(filename, (("Biden",), ("Trump",), ("iPhone",)), ",")


def generate_all() -> dict[str, str]:
    return {
        "csv": generate_sample_csv(),
        "existing": generate_existing_symspell_dict(),
        "whitelist": generate_whitelist(),
    }


if __name__ == "__main__":
    print(generate_all())
