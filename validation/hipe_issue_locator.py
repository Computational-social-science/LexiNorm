"""Compare disjoint fingerprints from a pinned HIPE item to four issue pages."""

import argparse
import hashlib
import json
import re
import unicodedata
from itertools import islice
from pathlib import Path

HIPE_COMMIT = "147f5bc3c7fb7e5c6b024a9ffd6503cd019fb9ea"
HIPE_PATH = "data/v2.1/hipe2020/en/HIPE-2022-v2.1-hipe2020-dev-en.tsv"
HIPE_BLOB = "374234193af3e4583c1ad18ed25c52dfbd07633a"
ITEM = "sn83030483-1790-03-03-a-i0001"
DOCUMENT = "# hipe2022:document_id = "
HEADER = (
    "TOKEN\tNE-COARSE-LIT\tNE-COARSE-METO\tNE-FINE-LIT\tNE-FINE-METO\t"
    "NE-FINE-COMP\tNE-NESTED\tNEL-LIT\tNEL-METO\tMISC"
)
PAGES = ("1", "2", "3", "4")
WORDS = re.compile(r"[^\W_]+")
WIDTH = 5
MIN_CHARS = 15
MIN_EXCLUSIVE = 3


def git_blob(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


def first_item_tokens(data):
    document = None
    header = False
    collected = []
    for raw in data.decode("utf-8-sig").split("\n"):
        row = raw.removesuffix("\r")
        if row.startswith(DOCUMENT):
            if document is not None:
                break
            document = row.removeprefix(DOCUMENT)
            if document != ITEM or not header:
                raise ValueError("The first HIPE document or column header differs")
            continue
        if row == HEADER and not header and document is None:
            header = True
        elif row.strip() and not row.startswith("#"):
            if document is None or row.count("\t") != 9:
                raise ValueError("Expected an item token row with ten columns")
            first = row.split("\t", 1)[0]
            if not first.strip():
                raise ValueError("The selected item contains an empty token field")
            collected.append(first)
    if not collected:
        raise ValueError("The selected HIPE item has no token rows")
    return collected


def normalized(text):
    return WORDS.findall(unicodedata.normalize("NFKC", text).casefold())


def article_blocks(text):
    words = normalized(text)
    seen = set()
    for ordinal, offset in enumerate(range(0, len(words) - WIDTH + 1, WIDTH)):
        block = tuple(words[offset : offset + WIDTH])
        if block not in seen and sum(map(len, block)) >= MIN_CHARS:
            seen.add(block)
            yield ordinal, block


def page_windows(text):
    words = normalized(text)
    if not words:
        raise ValueError("An issue page lacks OCR tokens")
    return set(zip(*(islice(words, offset, None) for offset in range(WIDTH))))


def compare(article, pages):
    if set(pages) != set(PAGES):
        raise ValueError("All four issue pages are required")
    windows = {page: page_windows(pages[page]) for page in PAGES}
    exclusive = dict.fromkeys(PAGES, 0)
    shared = missed = 0
    matches = []
    for ordinal, block in article_blocks(article):
        hits = [page for page in PAGES if block in windows[page]]
        if len(hits) == 1:
            exclusive[hits[0]] += 1
        elif hits:
            shared += 1
        else:
            missed += 1
        matches.append({"block_ordinal": ordinal, "pages": hits})
    supported = [page for page in PAGES if exclusive[page]]
    accepted = (
        supported[0]
        if len(supported) == 1 and exclusive[supported[0]] >= MIN_EXCLUSIVE
        else None
    )
    return {
        "informative_distinct_blocks": len(matches),
        "exclusive_by_page": exclusive,
        "shared": shared,
        "missed": missed,
        "matches": matches,
        "candidate_page": accepted,
    }


def run(tsv, pages):
    if git_blob(tsv) != HIPE_BLOB:
        raise ValueError("HIPE input differs from the pinned Git blob")
    article = " ".join(first_item_tokens(tsv))
    match = compare(
        article, {key: raw.decode("utf-8-sig") for key, raw in pages.items()}
    )
    return {
        "version": 1,
        "item": ITEM,
        "hipe_commit": HIPE_COMMIT,
        "hipe_path": HIPE_PATH,
        "hipe_git_blob": HIPE_BLOB,
        "page_ocr_sha256": {
            page: hashlib.sha256(pages[page]).hexdigest() for page in PAGES
        },
        **match,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tsv", type=Path, required=True)
    parser.add_argument("--page-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.output.exists():
            raise ValueError("Use a fresh output path")
        pages = {
            number: (args.page_dir / f"{number}.txt").read_bytes() for number in PAGES
        }
        result = run(args.tsv.read_bytes(), pages)
        with args.output.open("xb") as stream:
            stream.write((json.dumps(result, indent=2, sort_keys=True) + "\n").encode())
    except (OSError, ValueError) as err:
        parser.exit(2, f"HIPE issue linkage failed: {err}\n")


if __name__ == "__main__":
    main()
