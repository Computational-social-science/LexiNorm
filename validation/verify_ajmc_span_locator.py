"""Recount AjMC entity locations using an independent document and anchor scan."""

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
STATUSES = ("insufficient", "no_match", "ambiguous", "unique")
QID = re.compile(r"Q[0-9]+")
TYPE = re.compile(r"[^\s|]+")


def indexed_documents(training, selected):
    page = None
    rows = []
    ordinal = -1
    seen_header = False
    for raw in training.decode("utf-8-sig").split("\n"):
        line = raw.removesuffix("\r")
        if line.startswith(DOCUMENT):
            if page in selected:
                yield page, ordinal, rows
            page = line[len(DOCUMENT) :]
            ordinal += 1
            rows = []
        elif line == HEADER:
            seen_header = True
        elif line and not line.startswith("# "):
            if not seen_header or page is None:
                raise ValueError("Token row outside the registered training layout")
            if page in selected:
                fields = line.split("\t")
                if len(fields) != 10 or not fields[0].strip():
                    raise ValueError(f"Invalid token row in document {ordinal}")
                rows.append(fields)
    if page in selected:
        yield page, ordinal, rows


def reconstruct(rows):
    parts, starts, ends = [], [], []
    position = 0
    for index, row in enumerate(rows):
        if index and "NoSpaceAfter" not in rows[index - 1][9].split("|"):
            parts.append(" ")
            position += 1
        starts.append(position)
        parts.append(row[0])
        position += len(row[0])
        ends.append(position)
    return "".join(parts), starts, ends


def mentions(rows, starts, ends):
    seen = 0
    index = 0
    while index < len(rows):
        tag = rows[index][1]
        if tag in ("O", "_"):
            index += 1
            continue
        if not tag.startswith("B-") or not TYPE.fullmatch(tag[2:]):
            raise ValueError(f"Orphan or invalid literal coarse tag at row {index}")
        fine = tag[2:]
        stop = index + 1
        while stop < len(rows) and rows[stop][1] == "I-" + fine:
            stop += 1
        identifiers = {
            item
            for row in rows[index:stop]
            for item in row[7].split("|")
            if QID.fullmatch(item)
        }
        yield seen, fine, starts[index], ends[stop - 1], sorted(identifiers)
        seen += 1
        index = stop


def tokens(text):
    """Yield positions using a character scan equivalent to the registered regex."""
    stop = 0
    while stop < len(text):
        start = stop
        char = text[start]
        stop += 1
        if char.isspace():
            continue
        if char.isalnum() or char == "_":
            while stop < len(text) and (text[stop].isalnum() or text[stop] == "_"):
                stop += 1
        yield text[start:stop], start, stop


def anchor_pair(spans, start, end):
    if not any(lo == start for _, lo, _ in spans) or not any(
        hi == end for _, _, hi in spans
    ):
        return None
    left, right = [], []
    for token, lo, hi in spans:
        if lo < start < hi or lo < end < hi:
            return None
        if hi <= start:
            left.append(token)
        if lo >= end:
            right.append(token)
    left, right = left[-2:], right[:2]
    if all(
        len(side) == 2 and any(sum(c.isalnum() for c in token) >= 2 for token in side)
        for side in (left, right)
    ):
        return tuple(left), tuple(right)
    return None


def page_index(lines):
    """Index each consecutive pair, preserving all line and character positions."""
    references = {}
    for name, line in lines.items():
        spans = tuple(tokens(line))
        pairs = defaultdict(list)
        for index, (first, second) in enumerate(zip(spans, spans[1:])):
            pairs[first[0], second[0]].append(index)
        references[name] = line, spans, pairs
    return references


def search(anchors, references):
    status, reading, candidates = "insufficient", None, []
    if anchors:
        left, right = anchors
        for name, (_, spans, pairs) in sorted(references.items()):
            for lo in pairs.get(left, ()):
                for hi in pairs.get(right, ()):
                    if 1 <= hi - lo - 2 <= 8:
                        candidates.append(
                            {
                                "line": name,
                                "start": spans[lo + 2][1],
                                "end": spans[hi - 1][2],
                            }
                        )
        status = {0: "no_match", 1: "unique"}.get(len(candidates), "ambiguous")
        if status == "unique":
            hit = candidates[0]
            reading = references[hit["line"]][0][hit["start"] : hit["end"]]
    return {"status": status, "candidates": candidates, "reading": reading}


def wrong_pages(pages):
    works = defaultdict(list)
    for page in sorted(pages):
        works[page.rsplit("_", 1)[0]].append(page)
    controls = {}
    for group in works.values():
        if len(group) < 2:
            raise ValueError("Wrong-page control requires two pages per work")
        controls.update(zip(group, group[1:] + group[:1], strict=True))
    return controls


def independently_locate(training, pages):
    controls = wrong_pages(pages)
    indexes = {page: page_index(lines) for page, lines in pages.items()}
    entries = []
    seen = set()
    for page, ordinal, rows in indexed_documents(training, pages):
        if not rows:
            raise ValueError(f"Empty training record on {page}, document {ordinal}")
        seen.add(page)
        text, starts, ends = reconstruct(rows)
        spans = tuple(tokens(text))
        wrong = controls[page]
        for number, tag, start, end, identifiers in mentions(rows, starts, ends):
            anchors = anchor_pair(spans, start, end)
            entries.append(
                {
                    "page": page,
                    "document": ordinal,
                    "mention": number,
                    "type": tag,
                    "source_start": start,
                    "source_end": end,
                    "observed": text[start:end],
                    "nel_lit_ids": identifiers,
                    "wrong_page": wrong,
                    "correct": search(anchors, indexes[page]),
                    "wrong": search(anchors, indexes[wrong]),
                }
            )
    if seen != set(pages):
        raise ValueError("Registered training pages missing")
    return entries


def summarize(entries):
    result = {
        "mentions": len(entries),
        "correct": dict.fromkeys(STATUSES, 0),
        "wrong": dict.fromkeys(STATUSES, 0),
        "unique_correct_equal": 0,
        "unique_correct_changed": 0,
        "dual_unique": 0,
        "provisional_equal": 0,
        "provisional_changed": 0,
        "provisional_single_literal_qid": 0,
        "single_literal_qid": 0,
    }
    for entry in entries:
        correct, wrong = entry["correct"], entry["wrong"]
        result["correct"][correct["status"]] += 1
        result["wrong"][wrong["status"]] += 1
        linked = len(entry["nel_lit_ids"]) == 1
        result["single_literal_qid"] += linked
        if correct["status"] == "unique":
            disposition = (
                "equal" if entry["observed"] == correct["reading"] else "changed"
            )
            result[f"unique_correct_{disposition}"] += 1
            if wrong["status"] == "unique":
                result["dual_unique"] += 1
            else:
                result[f"provisional_{disposition}"] += 1
                result["provisional_single_literal_qid"] += linked
    return result


def evidence_digest(entry):
    encoded = json.dumps(
        entry, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def make_report(entries, pages, bindings):
    by_page = {page: [] for page in pages}
    by_type = defaultdict(list)
    for entry in entries:
        by_page[entry["page"]].append(entry)
        by_type[entry["type"]].append(entry)
    total = summarize(entries)
    correct_exceeds_wrong = total["correct"]["unique"] > total["wrong"]["unique"]
    has_changed = total["provisional_changed"] > 0
    return {
        "version": 1,
        "bindings": bindings,
        "pages": {page: summarize(items) for page, items in by_page.items()},
        "types": {kind: summarize(items) for kind, items in by_type.items()},
        "total": total,
        "gate": {
            "correct_exceeds_wrong": correct_exceeds_wrong,
            "provisional_changed": has_changed,
            "status": "PASS" if correct_exceeds_wrong and has_changed else "FAIL",
        },
        "mention_digests": [evidence_digest(item) for item in entries],
    }


def attest(raw_report, training, pages, bindings):
    normalized = raw_report.replace(b"\r\n", b"\n")
    claim = json.loads(normalized)
    entries = independently_locate(training, pages)
    expected = make_report(entries, pages, bindings)
    if not isinstance(claim, dict):
        raise ValueError("Published report is not an object")
    if evidence_digest(claim) != evidence_digest(expected):
        keys = sorted(set(claim) | set(expected))
        differences = ", ".join(
            key
            for key in keys
            if key not in claim
            or key not in expected
            or evidence_digest(claim[key]) != evidence_digest(expected[key])
        )
        raise ValueError(
            f"Published report differs from independent recount: {differences}"
        )
    return {
        "version": 1,
        "report_sha256_lf": hashlib.sha256(normalized).hexdigest(),
        "bindings": bindings,
        "checked_mentions": len(entries),
        "checked_pages": len(pages),
        "status": expected["gate"]["status"],
        "verified": True,
    }


def main():
    if __package__:
        from .ajmc_span_sources import load_frame
    else:
        from ajmc_span_sources import load_frame

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.output.exists():
            raise ValueError("Use a fresh attestation path")
        result = attest(args.report.read_bytes(), *load_frame(args.data_dir))
        with args.output.open("xb") as output:
            output.write((json.dumps(result, indent=2, sort_keys=True) + "\n").encode())
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(2, f"Independent AjMC span verification failed: {error}\n")


if __name__ == "__main__":
    main()
