import os
from collections import defaultdict

# try config helper
try:
    from src.spelling_checker.config import get_data_path
except Exception:
    from .config import get_data_path

try:
    import pandas as pd
    from metaphone import doublemetaphone
except Exception:
    pd = None

    def doublemetaphone(x):
        return ("", "")


class PhoneticGenerator:
    def __init__(self, vocab_csv_path=None):
        self.phonetic_map = defaultdict(list)
        self.enabled = False

        if not vocab_csv_path:
            vocab_csv_path = get_data_path("oewn_vocab_with_freq.csv")

        if vocab_csv_path and os.path.exists(vocab_csv_path) and pd is not None:
            self.load_vocab(vocab_csv_path)
            self.enabled = True
        else:
            print(
                f"PhoneticGenerator: No vocab file found at {vocab_csv_path} "
                "or pandas/metaphone not installed. Running in basic mode."
            )

    def load_vocab(self, csv_path):
        print(f"PhoneticGenerator: Loading vocab from {csv_path}...")
        try:
            df = pd.read_csv(csv_path, encoding="latin-1")
            df = df.sort_values("frequency_decimal", ascending=False).head(50000)

            count = 0
            for term in df["lemma"]:
                if not isinstance(term, str):
                    continue

                primary, secondary = doublemetaphone(term)

                if primary:
                    self.phonetic_map[primary].append(term)
                if secondary and secondary != primary:
                    self.phonetic_map[secondary].append(term)

                count += 1
            print(f"PhoneticGenerator: Indexed {count} terms.")

        except Exception as e:
            print(f"PhoneticGenerator: Error loading vocab: {e}")

    def get_candidates(self, word, max_candidates=10):
        if not self.enabled:
            return []

        primary, secondary = doublemetaphone(word)
        candidates = set()

        if primary:
            candidates.update(self.phonetic_map.get(primary, []))
        if secondary:
            candidates.update(self.phonetic_map.get(secondary, []))

        if word in candidates:
            candidates.remove(word)

        return list(candidates)[:max_candidates]


if __name__ == "__main__":
    csv_path = get_data_path("oewn_vocab_with_freq.csv")
    pg = PhoneticGenerator(csv_path)

    test_words = ["Phtisie", "Filip", "Nite"]
    for w in test_words:
        print(f"Candidates for '{w}': {pg.get_candidates(w)}")
