"""Shared standard-library parsing and output for dictionary builders."""

import csv
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path
from tempfile import NamedTemporaryFile

from .config import DataDir


def read_frequencies(csv_path: DataDir) -> dict[str, Decimal]:
    path = Path(csv_path)
    try:
        return _parse_csv(path, "utf-8-sig")
    except UnicodeDecodeError:
        return _parse_csv(path, "latin-1")


def _parse_csv(path: Path, encoding: str) -> dict[str, Decimal]:
    frequencies: dict[str, Decimal] = defaultdict(Decimal)
    with path.open(encoding=encoding, newline="") as stream:
        reader = csv.DictReader(stream)
        if not {"lemma", "frequency_decimal"}.issubset(reader.fieldnames or ()):
            raise ValueError(f"{path}: expected lemma and frequency_decimal columns")
        for row in reader:
            lemma = " ".join((row["lemma"] or "").split())
            raw_frequency = row["frequency_decimal"]
            if not lemma or not raw_frequency:
                continue
            if "|" in lemma:
                raise ValueError(f"{path}:{reader.line_num}: lemma contains '|'")
            try:
                frequency = Decimal(raw_frequency)
            except InvalidOperation as error:
                raise ValueError(
                    f"{path}:{reader.line_num}: invalid frequency"
                ) from error
            if not frequency.is_finite() or frequency < 0:
                raise ValueError(
                    f"{path}:{reader.line_num}: expected a nonnegative frequency"
                )
            frequencies[lemma] += frequency
    return dict(frequencies)


def write_entries(path: DataDir, entries: dict[str, int], separator: str) -> None:
    output = Path(path).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    stream = NamedTemporaryFile(
        dir=output.parent, mode="w", encoding="utf-8", newline="\n", delete=False
    )
    staged = Path(stream.name)
    try:
        with stream:
            for term, count in sorted(
                entries.items(), key=lambda entry: (-entry[1], entry[0])
            ):
                if count > 0:
                    stream.write(f"{term}{separator}{count}\n")
        staged.replace(output)
    finally:
        staged.unlink(missing_ok=True)


def require_distinct_outputs(
    inputs: tuple[DataDir, ...], outputs: tuple[DataDir, ...]
) -> None:
    claimed = [Path(source).resolve() for source in inputs]
    for destination in outputs:
        output = Path(destination).resolve()
        for other in claimed:
            if output == other or (
                output.exists() and other.exists() and output.samefile(other)
            ):
                raise ValueError(f"output {destination} aliases {other}")
        claimed.append(output)
