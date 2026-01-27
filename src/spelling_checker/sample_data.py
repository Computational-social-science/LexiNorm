import csv
import sys
from pathlib import Path

# Ensure project root on sys.path when executed as script
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from src.spelling_checker.config import get_data_path
except Exception:
    from .config import get_data_path


def generate_sample_csv(filename: str = "oewn_vocab_with_freq.csv"):
    """Generate a small OEWN-style CSV with columns 'lemma' and 'frequency_decimal'.

    This helper is intended for quick local testing in CI and devcontainer.
    """
    path = Path(get_data_path(filename))
    path.parent.mkdir(parents=True, exist_ok=True)

    rows = [
        ("the", 0.08167),
        ("of", 0.06749),
        ("and", 0.06024),
        ("united states", 0.0005),
        ("government", 0.0004),
        ("phthisis", 0.00001),
        ("iphone", 0.0002),
    ]

    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["lemma", "frequency_decimal"])
        for r in rows:
            writer.writerow([r[0], r[1]])

    return str(path)


def generate_existing_symspell_dict(filename: str = "symspell_freq_dict.txt"):
    path = Path(get_data_path(filename))
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "the 81670000",
        "of 67490000",
        "and 60240000",
        "united 500",
        "states 400",
    ]
    with open(path, "w", encoding="utf-8") as f:
        for ln in lines:
            f.write(ln + "\n")
    return str(path)


def generate_whitelist(filename: str = "whitelist.txt"):
    path = Path(get_data_path(filename))
    path.parent.mkdir(parents=True, exist_ok=True)
    entries = ["Biden", "Trump", "iPhone"]
    with open(path, "w", encoding="utf-8") as f:
        for e in entries:
            f.write(e + "\n")
    return str(path)


def generate_all():
    csvp = generate_sample_csv()
    dictp = generate_existing_symspell_dict()
    wl = generate_whitelist()
    return {"csv": csvp, "existing": dictp, "whitelist": wl}


if __name__ == "__main__":
    print(generate_all())
