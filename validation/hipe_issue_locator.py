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
EXTENSION_ITEM = "sn83030483-1790-03-31-a-i0004"
ITEM_ORDINALS = {ITEM: 0, EXTENSION_ITEM: 1}
GAZETTE = "sn83030483-"
PERSON_CAP = 16
DOCUMENT = "# hipe2022:document_id = "
HEADER = (
    "TOKEN\tNE-COARSE-LIT\tNE-COARSE-METO\tNE-FINE-LIT\tNE-FINE-METO\t"
    "NE-FINE-COMP\tNE-NESTED\tNEL-LIT\tNEL-METO\tMISC"
)
PAGES = ("1", "2", "3", "4")
WORDS = re.compile(r"[^\W_]+")
BIO = re.compile(r"([BI])-([^\s|]+)")
WIDTH = 5
MIN_CHARS = 15
MIN_EXCLUSIVE = 3


def git_blob(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


def documents(data):
    document = None
    header = False
    collected = []
    for raw in data.decode("utf-8-sig").split("\n"):
        row = raw.removesuffix("\r")
        if row.startswith(DOCUMENT):
            if document is not None:
                yield document, collected
                collected = []
            document = row.removeprefix(DOCUMENT)
            if not header:
                raise ValueError("The first HIPE document or column header differs")
            continue
        if row == HEADER and not header and document is None:
            header = True
        elif row.strip() and not row.startswith("#"):
            if document is None:
                raise ValueError("Expected a HIPE document before token rows")
            collected.append(row)
    if document is not None:
        yield document, collected


def checked_rows(rows):
    if not rows:
        raise ValueError("The selected HIPE item has no token rows")
    for row in rows:
        if row.count("\t") != 9:
            raise ValueError("Expected an item token row with ten columns")
        yield row


def bio_spans(tags):
    mention = -1
    active = None
    start = size = 0
    for index, tag in enumerate(tags):
        match = BIO.fullmatch(tag)
        if tag not in ("O", "_") and not match:
            raise ValueError("Invalid literal coarse BIO tag")
        if match and match[1] == "I":
            if active != match[2]:
                raise ValueError("An inside BIO token has no matching begin token")
        else:
            if active is not None:
                yield mention, start, index, active
            active = match[2] if match else None
            if active is not None:
                mention += 1
                start = index
        size = index + 1
    if active is not None:
        yield mention, start, size, active


def person_lengths(rows):
    tags = (row.split("\t", 2)[1] for row in checked_rows(rows))
    return [end - start for _, start, end, kind in bio_spans(tags) if kind == "pers"]


def check_blob(data):
    if git_blob(data) != HIPE_BLOB:
        raise ValueError("HIPE input differs from the pinned Git blob")


def select_gazette(data):
    """Select solely by coarse BIO lengths, reading the remaining item IDs first."""
    check_blob(data)
    records = iter(documents(data))
    first, rows = next(records, (None, []))
    if first != ITEM or person_lengths(rows):
        raise ValueError("Initial Gazette item or its absent person stratum differs")
    candidates = [(item, rows) for item, rows in records if item.startswith(GAZETTE)]
    if len(candidates) != 4 or len({item for item, _ in candidates}) != 4:
        raise ValueError("Expected four remaining distinct Gazette items")
    examined, selected = [], None
    for item, rows in candidates:
        lengths = person_lengths(rows)
        eligible = sum(length >= 2 for length in lengths[:PERSON_CAP])
        examined.append(
            {
                "item": item,
                "coarse_people": len(lengths),
                "multirow_in_first_16": eligible,
            }
        )
        if eligible:
            selected = item
            break
    return {
        "version": 1,
        "hipe_git_blob": HIPE_BLOB,
        "original_absent_item": ITEM,
        "candidate_items_in_title_after_first": len(candidates),
        "examined_in_order": examined,
        "selected": selected,
    }


def item_rows(data, item):
    if item not in ITEM_ORDINALS:
        raise ValueError("Unregistered HIPE item")
    if item != ITEM and select_gazette(data)["selected"] != item:
        raise ValueError("The extension item fails the registered Gazette selection")
    for ordinal, (document, rows) in enumerate(documents(data)):
        if ordinal == ITEM_ORDINALS[item]:
            if document != item:
                raise ValueError(
                    "The first HIPE document or selected item ordinal differs"
                )
            return checked_rows(rows)
    raise ValueError("The selected HIPE item is missing")


def item_tokens(data, item=ITEM):
    tokens = [row.split("\t", 1)[0] for row in item_rows(data, item)]
    if any(not token.strip() for token in tokens):
        raise ValueError("The selected item contains an empty token field")
    return tokens


def first_item_tokens(data):
    return item_tokens(data)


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


def run(tsv, pages, item=ITEM):
    check_blob(tsv)
    article = " ".join(item_tokens(tsv, item))
    match = compare(
        article, {key: raw.decode("utf-8-sig") for key, raw in pages.items()}
    )
    result = {
        "version": 1,
        "item": item,
        "hipe_commit": HIPE_COMMIT,
        "hipe_path": HIPE_PATH,
        "hipe_git_blob": HIPE_BLOB,
        "page_ocr_sha256": {
            page: hashlib.sha256(pages[page]).hexdigest() for page in PAGES
        },
        **match,
    }
    if item != ITEM:
        result["document"] = ITEM_ORDINALS[item]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tsv", type=Path, required=True)
    parser.add_argument("--page-dir", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--item", choices=ITEM_ORDINALS, default=ITEM)
    mode.add_argument("--select-gazette", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.output.exists():
            raise ValueError("Use a fresh output path")
        raw = args.tsv.read_bytes()
        if args.select_gazette:
            result = select_gazette(raw)
        else:
            if args.page_dir is None:
                raise ValueError("Supply the four-page OCR directory")
            pages = {
                number: (args.page_dir / f"{number}.txt").read_bytes()
                for number in PAGES
            }
            result = run(raw, pages, item=args.item)
        with args.output.open("xb") as stream:
            stream.write((json.dumps(result, indent=2, sort_keys=True) + "\n").encode())
    except (OSError, ValueError) as err:
        parser.exit(2, f"HIPE issue linkage failed: {err}\n")


if __name__ == "__main__":
    main()
