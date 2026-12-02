"""Locate AjMC training mentions using only their two flanking token pairs."""

import argparse
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

DOCUMENT = "# hipe2022:document_id = "
HEADER = (
    "TOKEN\tNE-COARSE-LIT\tNE-COARSE-METO\tNE-FINE-LIT\tNE-FINE-METO\t"
    "NE-FINE-COMP\tNE-NESTED\tNEL-LIT\tNEL-METO\tMISC"
)
TOKEN = re.compile(r"\w+|[^\w\s]")
TAG = re.compile(r"(B|I)-([^\s|]+)")
QID = re.compile(r"Q[0-9]+")
STATUSES = ("insufficient", "no_match", "ambiguous", "unique")
ROOT = Path(__file__).resolve().parents[1]


def documents(training, selected_pages):
    """Yield selected document records with their global ordinal and exact rows."""
    rows = []
    page = None
    ordinal = -1
    header_seen = False
    for raw in training.decode("utf-8-sig").split("\n"):
        line = raw.removesuffix("\r")
        if line.startswith(DOCUMENT):
            if page in selected_pages:
                yield page, ordinal, rows
            page = line.removeprefix(DOCUMENT)
            ordinal += 1
            rows = []
        elif line == HEADER:
            header_seen = True
        elif line and not line.startswith("# "):
            if not header_seen or page is None:
                raise ValueError(
                    "Token row outside the expected training document schema"
                )
            if page in selected_pages:
                fields = line.split("\t")
                if len(fields) != 10 or not fields[0].strip():
                    raise ValueError(f"Invalid token row on {page}, document {ordinal}")
                rows.append(fields)
    if page in selected_pages:
        yield page, ordinal, rows


def render(rows):
    pieces = []
    spans = []
    cursor = 0
    for index, row in enumerate(rows):
        if index and "NoSpaceAfter" not in rows[index - 1][9].split("|"):
            pieces.append(" ")
            cursor += 1
        token = row[0]
        pieces.append(token)
        spans.append((cursor, cursor + len(token)))
        cursor += len(token)
    return "".join(pieces), spans


def mentions(page, ordinal, rows, passage, offsets):
    """Read full literal BIO spans and project them to the rendered source."""
    index, mention_number = 0, 0
    while index < len(rows):
        tag = rows[index][1]
        if tag in ("O", "_"):
            index += 1
            continue
        match = TAG.fullmatch(tag)
        if not match or match[1] != "B":
            raise ValueError(
                f"Invalid or orphaned literal BIO tag {tag!r} on {page}, "
                f"document {ordinal}, token {index}"
            )
        entity_type = match[2]
        end_index = index + 1
        while end_index < len(rows) and rows[end_index][1] == f"I-{entity_type}":
            end_index += 1
        start, end = offsets[index][0], offsets[end_index - 1][1]
        ids = sorted(
            {
                entity_id
                for row in rows[index:end_index]
                for entity_id in row[7].split("|")
                if QID.fullmatch(entity_id)
            }
        )
        yield {
            "page": page,
            "document": ordinal,
            "mention": mention_number,
            "type": entity_type,
            "source_start": start,
            "source_end": end,
            "observed": passage[start:end],
            "nel_lit_ids": ids,
        }
        index = end_index
        mention_number += 1


def strong(pair):
    return any(sum(char.isalnum() for char in word) >= 2 for word in pair)


def anchors(tokens, start, end):
    """Return nearby anchors when both endpoints coincide with token boundaries."""
    left = next(
        (i for i, token in enumerate(tokens) if token.start() == start), len(tokens)
    )
    right_end = next((i for i, token in enumerate(tokens) if token.end() == end), -1)
    if not (2 <= left <= right_end < len(tokens) - 2):
        return None
    before = tuple(token.group() for token in tokens[left - 2 : left])
    after = tuple(token.group() for token in tokens[right_end + 1 : right_end + 3])
    if strong(before) and strong(after):
        return before, after
    return None


def locate(context, lines):
    """Use the four anchors to find all same-line manual intervals."""
    if context is None:
        return {"status": "insufficient", "candidates": [], "reading": None}
    before, after = context
    candidates = []
    for line, body in sorted(lines.items()):
        tokens = list(TOKEN.finditer(body))
        words = tuple(token.group() for token in tokens)
        for focal_start in range(2, len(words) - 2):
            if words[focal_start - 2 : focal_start] != before:
                continue
            latest = min(focal_start + 8, len(words) - 2)
            for focal_stop in range(focal_start + 1, latest + 1):
                if words[focal_stop : focal_stop + 2] == after:
                    candidates.append(
                        {
                            "line": line,
                            "start": tokens[focal_start].start(),
                            "end": tokens[focal_stop - 1].end(),
                        }
                    )
    if len(candidates) == 1:
        matched = candidates[0]
        return {
            "status": "unique",
            "candidates": candidates,
            "reading": lines[matched["line"]][matched["start"] : matched["end"]],
        }
    return {
        "status": "ambiguous" if candidates else "no_match",
        "candidates": candidates,
        "reading": None,
    }


def wrong_pages(pages):
    by_work = defaultdict(list)
    for page in sorted(pages):
        work, _ = page.rsplit("_", 1)
        by_work[work].append(page)
    result = {}
    for scans in by_work.values():
        if len(scans) < 2:
            raise ValueError("Wrong-page control needs another scan in each work")
        result.update(zip(scans, scans[1:] + scans[:1], strict=True))
    return result


def tally(entries):
    result = {
        "mentions": len(entries),
        "correct": dict.fromkeys(STATUSES, 0),
        "wrong": dict.fromkeys(STATUSES, 0),
        "unique_correct_equal": 0,
        "unique_correct_changed": 0,
        "dual_unique": 0,
        "provisional_equal": 0,
        "provisional_changed": 0,
        "single_literal_qid": 0,
        "provisional_single_literal_qid": 0,
    }
    for entry in entries:
        correct, wrong = entry["correct"], entry["wrong"]
        result["correct"][correct["status"]] += 1
        result["wrong"][wrong["status"]] += 1
        single_qid = len(entry["nel_lit_ids"]) == 1
        result["single_literal_qid"] += single_qid
        if correct["status"] != "unique":
            continue
        effect = "equal" if entry["observed"] == correct["reading"] else "changed"
        result[f"unique_correct_{effect}"] += 1
        if wrong["status"] == "unique":
            result["dual_unique"] += 1
        else:
            result[f"provisional_{effect}"] += 1
            result["provisional_single_literal_qid"] += single_qid
    return result


def fingerprint(entry):
    encoded = json.dumps(
        entry, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()
    return hashlib.sha256(encoded).hexdigest()


def evaluate(training, page_lines, bindings):
    wrong = wrong_pages(page_lines)
    entries = []
    by_page = {page: [] for page in page_lines}
    by_type = defaultdict(list)
    seen = set()
    for page, ordinal, rows in documents(training, page_lines):
        seen.add(page)
        if not rows:
            raise ValueError(f"Empty training record on {page}, document {ordinal}")
        passage, offsets = render(rows)
        tokens = list(TOKEN.finditer(passage))
        for entry in mentions(page, ordinal, rows, passage, offsets):
            flank = anchors(tokens, entry["source_start"], entry["source_end"])
            entry.update(
                wrong_page=wrong[page],
                correct=locate(flank, page_lines[page]),
                wrong=locate(flank, page_lines[wrong[page]]),
            )
            entries.append(entry)
            by_page[page].append(entry)
            by_type[entry["type"]].append(entry)
    if seen != set(page_lines):
        raise ValueError("Selected training pages missing")
    total = tally(entries)
    exceeds = total["correct"]["unique"] > total["wrong"]["unique"]
    changed = total["provisional_changed"] > 0
    public = {
        "version": 1,
        "bindings": bindings,
        "pages": {page: tally(group) for page, group in by_page.items()},
        "types": {kind: tally(group) for kind, group in by_type.items()},
        "total": total,
        "gate": {
            "correct_exceeds_wrong": exceeds,
            "provisional_changed": changed,
            "status": "PASS" if exceeds and changed else "FAIL",
        },
        "mention_digests": [fingerprint(entry) for entry in entries],
    }
    private = {"version": 1, "bindings": bindings, "mentions": entries}
    return public, private


def write_json(path, record):
    raw = json.dumps(record, sort_keys=True, ensure_ascii=False, indent=2) + "\n"
    with path.open("xb") as stream:
        stream.write(raw.encode())


def main():
    if __package__:
        from .ajmc_span_sources import load_frame
    else:
        from ajmc_span_sources import load_frame

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-dir", type=Path, default=ROOT / ".local-data/ajmc-source"
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--private-output", type=Path)
    args = parser.parse_args()
    try:
        targets = (
            [args.output, args.private_output] if args.private_output else [args.output]
        )
        if len({path.resolve() for path in targets}) != len(targets) or any(
            path.exists() for path in targets
        ):
            raise ValueError("Use distinct, fresh output paths")
        public, private = evaluate(*load_frame(args.data_dir))
        if args.private_output:
            write_json(args.private_output, private)
        write_json(args.output, public)
    except (KeyError, OSError, TypeError, ValueError) as error:
        parser.exit(2, f"AjMC span location failed: {error}\n")


if __name__ == "__main__":
    main()
