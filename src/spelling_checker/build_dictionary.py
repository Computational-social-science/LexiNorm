import argparse
import sys
from pathlib import Path

import pandas as pd

# Ensure project root on sys.path when executed as script
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from src.spelling_checker.config import get_data_path
except Exception:
    from .config import get_data_path


def build_symspell_dictionary(
    csv_path: str, output_path: str, scale_factor: int = 1_000_000_000
):
    print(f"Reading CSV from {csv_path}...")

    df = None
    encodings = ["utf-8", "latin-1", "cp1252", "iso-8859-1"]

    for enc in encodings:
        try:
            print(f"Trying encoding: {enc}...")
            df = pd.read_csv(csv_path, encoding=enc)
            print(f"Success with {enc}")
            break
        except UnicodeDecodeError:
            print(f"Failed with {enc}")
        except Exception as e:
            print(f"Failed with {enc} due to {e}")

    if df is None:
        raise ValueError("Could not read CSV with any of the attempted encodings.")

    # Check structure
    required_cols = ["lemma", "frequency_decimal"]
    missing_cols = [col for col in required_cols if col not in df.columns]
    if missing_cols:
        # Sometimes CSVs have weird headers or separators.
        # Let's inspect columns if we fail.
        print(f"Columns found: {df.columns.tolist()}")
        raise ValueError(f"CSV missing columns: {missing_cols}")

    print(f"Initial rows: {len(df)}")

    # 1. Clean data
    df["lemma"] = df["lemma"].astype(str)

    # 2. Aggregation
    print("Aggregating frequencies by lemma...")
    # Sum frequencies for same word (different POS)
    grouped = df.groupby("lemma")["frequency_decimal"].sum().reset_index()

    # 3. Convert to integer count
    grouped["count"] = (grouped["frequency_decimal"] * scale_factor).astype(int)

    # 4. Filter out entries with 0 count
    grouped = grouped[grouped["count"] > 0]

    # 5. Sort by count descending
    grouped = grouped.sort_values(by="count", ascending=False)

    print(f"Unique words after aggregation: {len(grouped)}")
    print("Top 10 words:")
    print(grouped.head(10))

    # 6. Write to file
    print(f"Writing to {output_path}...")

    # Check for spaces
    has_space = grouped["lemma"].str.contains(" ")
    words_with_space = grouped[has_space]
    if not words_with_space.empty:
        print(f"Warning: {len(words_with_space)} entries contain spaces.")
        # We'll filter them out for the unigram dictionary to be safe
        # Or we can write them, but warn user.
        # For a standard spell checker, unigrams shouldn't have spaces.
        # Let's filter them out to avoid confusing SymSpell's unigram parser
        # unless we are sure.
        print("Filtering out words with spaces for Unigram dictionary compatibility.")
        grouped = grouped[~has_space]

    with open(output_path, "w", encoding="utf-8") as f:
        for _, row in grouped.iterrows():
            f.write(f"{row['lemma']} {row['count']}\n")

    print("Done.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Build SymSpell unigram dictionary from OEWN-style CSV"
    )
    parser.add_argument(
        "--csv", help="Input CSV path (OEWN vocab)", default="oewn_vocab_with_freq.csv"
    )
    parser.add_argument(
        "--out", help="Output unigram file", default="my_symspell_dict.txt"
    )
    parser.add_argument(
        "--scale",
        type=int,
        default=1_000_000_000,
        help="Scale factor for frequency to counts",
    )
    args = parser.parse_args()

    csv_file = get_data_path(args.csv)
    output_file = get_data_path(args.out)
    build_symspell_dictionary(csv_file, output_file, scale_factor=args.scale)
