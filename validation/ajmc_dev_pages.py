"""Crosswalk pinned English development page metadata to manual OCR line pairs."""

import argparse
import json
from collections import Counter
from pathlib import Path

if __package__:
    from . import ajmc_train_pages as inventory
else:
    import ajmc_train_pages as inventory

NE_COMMIT = inventory.NE_COMMIT
NE_PATH = inventory.NE_PATH.replace("train-en", "dev-en")
GT_COMMIT = inventory.GT_COMMIT


def run(dev_tsv, tree, train_tsv):
    if inventory.git_blob(train_tsv) != inventory.NE_BLOB:
        raise ValueError("Training page exclusion frame differs from pinned input")
    training = inventory.training_pages(train_tsv)
    development = inventory.training_pages(dev_tsv)
    listing = json.loads(tree)
    paired, _ = inventory.ground_truth(listing)
    matched = (development.keys() - training.keys()) & paired.keys()
    counts = Counter()
    for row in listing["tree"]:
        match = inventory.LINE.fullmatch(row["path"])
        if match and match["side"] == "gt.txt":
            key = (match["work"], match["page"])
            if key in matched:
                counts[key] += 1
    if set(counts) != matched:
        raise ValueError("Paired page and physical line inventory disagree")
    works = sorted({work for work, _ in matched})
    pages = [
        {"work": work, "page": page, "manual_line_pairs": counts[(work, page)]}
        for work, page in sorted(matched)
    ]
    return {
        "version": 1,
        "scope": "English v0.4 development metadata joined to pinned manual OCR paths, excluding all training pages",
        "named_entity_commit": NE_COMMIT,
        "named_entity_path": NE_PATH,
        "named_entity_git_blob": inventory.git_blob(dev_tsv),
        "named_entity_bytes": len(dev_tsv),
        "development_document_records": sum(development.values()),
        "development_unique_pages": len(development),
        "development_pages_with_repeated_records": sum(
            n > 1 for n in development.values()
        ),
        "training_page_exclusion_blob": inventory.NE_BLOB,
        "training_unique_pages_excluded": len(training),
        "ocr_commit": GT_COMMIT,
        "ocr_line_path_and_blob_sha256": inventory.checked_line_list(listing),
        "eligible_disjoint_pages": len(matched),
        "eligible_work_count": len(works),
        "eligible_manual_line_pairs": sum(counts.values()),
        "eligible_works": works,
        "pages": pages,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--development", type=Path, required=True)
    parser.add_argument("--training", type=Path, required=True)
    parser.add_argument("--tree", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = run(
            args.development.read_bytes(),
            args.tree.read_bytes(),
            args.training.read_bytes(),
        )
        with args.output.open("xb") as stream:
            stream.write((json.dumps(result, indent=2, sort_keys=True) + "\n").encode())
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.exit(2, f"AjMC development page crosswalk failed: {exc}\n")


if __name__ == "__main__":
    main()
