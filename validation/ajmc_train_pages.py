"""Join AjMC English training page metadata to manual OCR line-pair paths."""

import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

NE_COMMIT = "c78ba8f8efe0ebf4656cdd98505477d392951c3d"
NE_PATH = "data/release/v0.4/ajmc-v0.4-train-en.tsv"
NE_BLOB = "5bd6613da6f0a1a0e159012b6a484a51cf0ebdc8"
NE_BYTES = 995486
GT_COMMIT = "d2c4b09d12c2f73f804860938a7259317dca603c"
GT_LINE_LIST = "c23a7d814c10134d5124219a514b90d460d13f44c9ef4c919bf9470f3dd57125"
DOCUMENT = b"# hipe2022:document_id = "
SOURCE = b"# hipe2022:original_source = data/preparation/corpus/en/retokenized/"
PAGE = re.compile(rb"([A-Za-z0-9]+)_([0-9]{4})")
LINE = re.compile(
    r"data/(?P<work>[A-Za-z0-9]+)/GT-pairs/(?P=work)_"
    r"(?P<page>[0-9]{4})_(?P<line>[0-9]+)\.(?P<side>gt\.txt|png)"
)


def git_blob(raw):
    return hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()


def training_pages(raw):
    sources, documents = [], []
    for line in raw.splitlines():
        if line.startswith(DOCUMENT):
            documents.append(line.removeprefix(DOCUMENT))
        if line.startswith(SOURCE) and line.endswith(b".xmi"):
            sources.append(line.removeprefix(SOURCE).removesuffix(b".xmi"))
        elif line.startswith(b"# hipe2022:original_source"):
            raise ValueError("Unknown training source locator convention")
    if not documents or sources != documents:
        raise ValueError("Training document and source page records disagree")
    counts = Counter()
    for document in documents:
        match = PAGE.fullmatch(document)
        if match is None:
            raise ValueError("Unknown training document ID convention")
        work, page = match.groups()
        counts[work.decode(), page.decode()] += 1
    return counts


def ground_truth(tree):
    if tree["sha"] != GT_COMMIT or tree["truncated"] is not False:
        raise ValueError("OCR tree revision or completeness differs")
    sides = defaultdict(set)
    for row in tree["tree"]:
        path = row["path"]
        if "/GT-pairs/" not in path:
            continue
        match = LINE.fullmatch(path)
        if row["type"] != "blob" or match is None:
            raise ValueError("Unexpected OCR line-pair path convention")
        work, page, line, side = match.groups()
        key = work, page, line
        if side in sides[key]:
            raise ValueError("Duplicate OCR line member")
        sides[key].add(side)
    if not sides:
        raise ValueError("OCR line-pair inventory is empty")
    paired = Counter(key[:2] for key, sides in sides.items() if len(sides) == 2)
    unmatched = Counter(
        path for sides in sides.values() if len(sides) == 1 for path in sides
    )
    return paired, unmatched


def summary(training, paired, unmatched):
    works = sorted({work for work, _ in training})
    matched = training.keys() & paired.keys()
    return {
        "training_document_records": sum(training.values()),
        "training_unique_pages": len(training),
        "training_pages_with_repeated_records": sum(n > 1 for n in training.values()),
        "training_work_count": len(works),
        "ocr_paired_works": len({work for work, _ in paired}),
        "ocr_pages_with_pairs": len(paired),
        "ocr_line_pairs": sum(paired.values()),
        "ocr_unpaired_paths": {side: unmatched[side] for side in ("gt.txt", "png")},
        "overlapping_works": len(set(works) & {work for work, _ in paired}),
        "pages_with_pairs_in_both": len(matched),
        "line_pairs_on_matched_pages": sum(paired[key] for key in matched),
        "works": [
            {
                "work": work,
                "training_pages": sum(key[0] == work for key in training),
                "ocr_pages_with_pairs": sum(key[0] == work for key in paired),
                "pages_with_pairs_in_both": sum(key[0] == work for key in matched),
                "line_pairs_on_matched_pages": sum(
                    paired[key] for key in matched if key[0] == work
                ),
            }
            for work in works
        ],
    }


def checked_line_list(tree):
    rows = sorted(
        (entry["path"], entry["sha"])
        for entry in tree["tree"]
        if "/GT-pairs/" in entry["path"]
    )
    encoded = json.dumps(rows, ensure_ascii=True, separators=(",", ":")).encode()
    fingerprint = hashlib.sha256(encoded).hexdigest()
    if fingerprint != GT_LINE_LIST:
        raise ValueError("Frozen manual line path or blob differs")
    return fingerprint


def run(tsv, tree):
    if len(tsv) != NE_BYTES or git_blob(tsv) != NE_BLOB:
        raise ValueError("English training blob does not match the fixed input")
    listing = json.loads(tree)
    return {
        "version": 1,
        "scope": "English v0.4 training metadata and OCR line-pair inventory",
        "named_entity_commit": NE_COMMIT,
        "named_entity_path": NE_PATH,
        "named_entity_git_blob": NE_BLOB,
        "ocr_commit": GT_COMMIT,
        "ocr_line_path_and_blob_sha256": checked_line_list(listing),
        **summary(training_pages(tsv), *ground_truth(listing)),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("training", "tree", "output"):
        parser.add_argument("--" + flag, type=Path, required=True)
    args = parser.parse_args()
    try:
        result = run(args.training.read_bytes(), args.tree.read_bytes())
        with args.output.open("xb") as stream:
            stream.write((json.dumps(result, indent=2, sort_keys=True) + "\n").encode())
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.exit(2, f"AjMC training page crosswalk failed: {exc}\n")


if __name__ == "__main__":
    main()
