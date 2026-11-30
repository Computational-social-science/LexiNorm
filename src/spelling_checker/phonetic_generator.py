"""Index optional OEWN vocabulary using Metaphone."""

from collections import defaultdict
from pathlib import Path
from typing import Optional

from .config import DataDir, selected_data_dir
from .dictionary_tools import read_frequencies


class PhoneticGenerator:
    def __init__(self, vocab_csv_path: Optional[DataDir] = None):
        self.phonetic_map: dict[str, list[str]] = defaultdict(list)
        self.enabled = False
        if vocab_csv_path is None:
            data_dir = selected_data_dir()
            vocab_csv_path = data_dir / "oewn_vocab_with_freq.csv" if data_dir else None
        if vocab_csv_path is None or not Path(vocab_csv_path).is_file():
            self.status = (
                "unavailable (provide oewn_vocab_with_freq.csv in the data directory)"
            )
            return
        try:
            from metaphone import doublemetaphone

            self.encode = doublemetaphone
            self.load_vocab(vocab_csv_path)
            self.enabled = True
            self.status = "enabled"
        except Exception as error:
            self.status = f"unavailable ({error})"

    def load_vocab(self, csv_path: DataDir) -> None:
        frequencies = read_frequencies(csv_path)
        ranked = sorted(frequencies, key=lambda term: (-frequencies[term], term))
        self.phonetic_map.clear()
        for term in ranked[:50_000]:
            for code in dict.fromkeys(self.encode(term)):
                if code:
                    self.phonetic_map[code].append(term)

    def get_candidates(self, word: str, max_candidates: int = 10) -> list[str]:
        if not self.enabled:
            return []
        candidates = dict.fromkeys(
            term
            for code in self.encode(word)
            for term in self.phonetic_map.get(code, ())
            if term.lower() != word.lower()
        )
        return list(candidates)[:max_candidates]
