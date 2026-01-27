import argparse
import sys
from pathlib import Path

import pandas as pd

# Ensure project root is on sys.path when run as script
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from src.spelling_checker.config import get_data_path
except Exception:
    from .config import get_data_path


def improve_dictionary(
    oewn_csv_path: str,
    existing_txt_path: str,
    output_unigram: str,
    output_bigram: str,
):
    print("--- Improving Dictionary (Unigram & Bigram) ---")

    # 1. Load OEWN (High quality content words)
    print(f"Loading OEWN from {oewn_csv_path}...")
    try:
        df_oewn = pd.read_csv(oewn_csv_path, encoding="utf-8")
    except UnicodeDecodeError:
        df_oewn = pd.read_csv(oewn_csv_path, encoding="latin-1")

    df_oewn["lemma"] = df_oewn["lemma"].astype(str)

    # Aggregate OEWN
    # Convert decimal frequency to a count scale (e.g. 1 billion)
    SCALE = 1_000_000_000

    # Group by lemma to handle duplicates (different POS)
    oewn_grouped = df_oewn.groupby("lemma")["frequency_decimal"].sum()

    # 2. Split into Unigrams and Bigrams
    print("Splitting OEWN into Unigrams and Bigrams...")

    # Identify phrases (lemmas with spaces)
    # Note: OEWN might have multi-word expressions like "United States"
    is_phrase = oewn_grouped.index.str.contains(" ")

    # Unigrams from OEWN
    oewn_unigrams = oewn_grouped[~is_phrase].reset_index()
    oewn_unigram_dict = dict(
        zip(
            oewn_unigrams["lemma"],
            (oewn_unigrams["frequency_decimal"] * SCALE).astype(int),
        )
    )

    # Bigrams from OEWN
    # Boost bigrams by 1000x relative to unigrams
    # to fix "United Stats" -> "United States"
    oewn_bigrams = oewn_grouped[is_phrase].reset_index()
    oewn_bigram_dict = dict(
        zip(
            oewn_bigrams["lemma"],
            (oewn_bigrams["frequency_decimal"] * SCALE * 1000).astype(int),
        )
    )

    print(f"Loaded {len(oewn_unigram_dict)} unigrams from OEWN.")
    print(f"Loaded {len(oewn_bigram_dict)} bigrams from OEWN.")

    # 3. Process Existing SymSpell Dict (Source of function words)
    print(f"Loading existing dict from {existing_txt_path}...")
    existing_dict = {}
    with open(existing_txt_path, "r", encoding="latin-1") as f:
        for line in f:
            parts = line.strip().split()
            if len(parts) >= 2:
                word = parts[0]
                try:
                    count = int(parts[1])
                    existing_dict[word] = count
                except ValueError:
                    pass

    # 4. Merge Unigrams & Boost
    max_oewn = max(oewn_unigram_dict.values()) if oewn_unigram_dict else 0
    final_unigram_dict = oewn_unigram_dict.copy()

    # Add words from existing dict if not in OEWN
    added_count = 0
    for word, count in existing_dict.items():
        if word not in final_unigram_dict:
            final_unigram_dict[word] = count
            added_count += 1
    print(f"Added {added_count} unigrams from existing dict.")

    # Boost critical function words
    critical_words = {
        "the": 1.5,
        "of": 1.0,
        "and": 1.0,
        "to": 1.0,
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

    print("Boosting critical function words and adding Capitalized versions...")
    for word, multiplier in critical_words.items():
        target_count = int(max_oewn * multiplier)

        # 1. Lowercase version
        if word in final_unigram_dict:
            if final_unigram_dict[word] < target_count:
                final_unigram_dict[word] = target_count
        else:
            final_unigram_dict[word] = target_count

        # 2. Capitalized version (e.g., "The")
        cap_word = word.capitalize()
        # Usually Capitalized word frequency is lower than lowercase,
        # but let's give it a decent count
        # say 20% of lowercase count, or at least enough to be found.
        # Actually, if we want "The" to be corrected from "Thw", "The" must exist.
        cap_target = int(target_count * 0.2)

        if cap_word in final_unigram_dict:
            if final_unigram_dict[cap_word] < cap_target:
                final_unigram_dict[cap_word] = cap_target
        else:
            final_unigram_dict[cap_word] = cap_target

    # Add Bigrams to Unigram Dictionary
    # to support "United Stats" -> "United States" as a single token
    print("Merging Bigrams into Unigram Dictionary...")
    for phrase, count in oewn_bigram_dict.items():
        # Add to unigram dict if not present or if count is higher
        if phrase not in final_unigram_dict or final_unigram_dict[phrase] < count:
            final_unigram_dict[phrase] = count

    # 5. Write to files
    print(f"Writing unigram dictionary to {output_unigram}...")
    sorted_unigrams = sorted(
        final_unigram_dict.items(), key=lambda x: x[1], reverse=True
    )
    with open(output_unigram, "w", encoding="utf-8") as f:
        for word, count in sorted_unigrams:
            # Use pipe separator to allow phrases with spaces
            f.write(f"{word}|{count}\n")

    print(f"Writing bigram dictionary to {output_bigram}...")
    sorted_bigrams = sorted(oewn_bigram_dict.items(), key=lambda x: x[1], reverse=True)
    with open(output_bigram, "w", encoding="utf-8") as f:
        for phrase, count in sorted_bigrams:
            # Use pipe as separator to avoid conflict with commas in phrases
            f.write(f"{phrase}|{count}\n")

    print("Done.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=(
            "Improve unigram & bigram dictionaries "
            "from OEWN CSV and existing symspell dict"
        )
    )
    parser.add_argument("--csv", default="oewn_vocab_with_freq.csv")
    parser.add_argument("--existing", default="symspell_freq_dict.txt")
    parser.add_argument("--out-unigram", default="improved_symspell_dict.txt")
    parser.add_argument("--out-bigram", default="improved_bigram_dict.txt")
    args = parser.parse_args()

    csv_file = get_data_path(args.csv)
    existing_txt = get_data_path(args.existing)
    output_unigram = get_data_path(args.out_unigram)
    output_bigram = get_data_path(args.out_bigram)

    improve_dictionary(csv_file, existing_txt, output_unigram, output_bigram)
