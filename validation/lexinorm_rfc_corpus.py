"""Extract the entire fixed RFC 8000–8999 text range from local RFC Editor files.

Transport the raw files identified by the official XML inventory with
``rsync --files-from=selected-files.txt rsync.rfc-editor.org::rfcs-text-only/ texts/``.
Use the ``inventory`` subcommand to create selected-files.txt before downloading.
The ``build`` subcommand operates offline and writes JSONL and provenance.
"""

import argparse
import hashlib
import json
import re
from pathlib import Path
from xml.etree import ElementTree

FIRST, LAST = 8000, 8999
NAMESPACE = "{https://www.rfc-editor.org/rfc-index}"
INDEX_URL = "https://www.rfc-editor.org/rfc-index.xml"
TEXT_URL = "https://www.rfc-editor.org/rfc/rfc{}.txt"
RULE = (
    "Raw source bytes hashed before decoding strict UTF-8; normalize physical "
    "line endings and form feeds to LF. Start at the first unindented numbered "
    "section 1. Stop at an unindented references, appendix, or backmatter heading. "
    "Keep exactly three-space-indented, letter-starting lines with at least two "
    "alphabetic words, excluding explicit code blocks, common source syntax, "
    "and contents entries. Deeper-indented prose and some list continuations "
    "are omitted. These heuristics can retain prose-like examples. Preserve "
    "physical line boundaries and emit one record per nonempty RFC."
)
NUMBERED = r"[1-9][0-9]*(?:\.[0-9]+)*\.?[ \t]+"
FIRST_SECTION = re.compile(r"^1\.?[ \t]+\S")
BACKMATTER = re.compile(
    r"^(?:" + NUMBERED + r")?(?:(?:normative |informative )?references\b|"
    r"appendi(?:x|ces)\b|acknowledg[e]?ments\b|contributors\b|"
    r"authors?['’]?\s+(?:addresses|address)\b)",
    re.IGNORECASE,
)
AUTHOR_LINE = re.compile(r"(?m)^Request for Comments:[ \t]*([0-9]+)\b")
CODE_MARKER = re.compile(r"^<CODE (BEGINS|ENDS)>", re.IGNORECASE)
ART_OR_CODE = re.compile(r"[{}|=<>]|\.{2,}\s+\d+$|^[A-Za-z]\w*\s*:\s*\d")
WORD = re.compile(r"\b[A-Za-z]+\b")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def inventory(index):
    root = ElementTree.fromstring(index)
    if root.tag != NAMESPACE + "rfc-index":
        raise ValueError("Expected the RFC Editor XML index")
    published, unissued, seen = [], [], set()
    for entry in root:
        identifier = entry.findtext(NAMESPACE + "doc-id", "")
        if not re.fullmatch(r"RFC[0-9]+", identifier):
            continue
        number = int(identifier[3:])
        if not FIRST <= number <= LAST:
            continue
        if number in seen:
            raise ValueError(f"Duplicate RFC index entry {number}")
        seen.add(number)
        if entry.tag == NAMESPACE + "rfc-not-issued-entry":
            unissued.append(number)
            continue
        formats = entry.findall(f"{NAMESPACE}format/{NAMESPACE}file-format")
        if entry.tag != NAMESPACE + "rfc-entry" or not any(
            tag.text == "TXT" for tag in formats
        ):
            raise ValueError(f"RFC {number} has no published TXT entry")
        published.append(number)
    absent = set(range(FIRST, LAST + 1)) - seen
    if absent:
        raise ValueError(f"Unaccounted RFC index IDs: {sorted(absent)}")
    return sorted(published), sorted(unissued)


def extract(raw, number):
    text = (
        raw.decode("utf-8-sig")
        .replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace("\f", "\n")
    )
    identity = AUTHOR_LINE.search(text[:4096])
    if identity is None or int(identity[1]) != number:
        raise ValueError(f"RFC {number} text has a missing or incorrect identity")
    body, in_code = [], False
    started = False
    for line in text.split("\n"):
        if not started:
            started = FIRST_SECTION.match(line) is not None
            continue
        code = CODE_MARKER.match(line.lstrip())
        if code:
            in_code = code[1].upper() == "BEGINS"
            continue
        if in_code:
            continue
        if BACKMATTER.match(line):
            break
        candidate = line[3:].rstrip()
        if (
            line.startswith("   ")
            and candidate
            and candidate[0].isalpha()
            and len(WORD.findall(candidate)) >= 2
            and not ART_OR_CODE.search(candidate)
        ):
            body.append(candidate)
    return "\n".join(body)


def json_bytes(data, *, indent=None):
    return (
        json.dumps(data, indent=indent, ensure_ascii=False, sort_keys=True).encode(
            "utf-8"
        )
        + b"\n"
    )


def build(index, texts):
    published, unissued = inventory(index)
    entries = {number: "TXT" for number in published}
    entries.update({number: "unissued" for number in unissued})
    inventory_bytes = "".join(
        f"{number}\t{status}\n" for number, status in sorted(entries.items())
    ).encode("ascii")
    records, sources = [], []
    for number in published:
        identifier = f"rfc{number}"
        raw = (texts / f"{identifier}.txt").read_bytes()
        prose = extract(raw, number)
        sources.append(
            {
                "bytes": len(raw),
                "extracted": bool(prose),
                "id": identifier,
                "sha256": digest(raw),
                "url": TEXT_URL.format(number),
            }
        )
        if prose:
            records.append(json_bytes({"id": identifier, "text": prose}))
    corpus = b"".join(records)
    return corpus, {
        "schema": "lexinorm-rfc-context-v1",
        "selection": {
            "first": FIRST,
            "last": LAST,
            "published": len(published),
            "unissued": unissued,
            "absent": [],
        },
        "index": {
            "url": INDEX_URL,
            "sha256": digest(inventory_bytes),
            "fingerprint": "ascending registered IDs as ASCII ID<TAB>TXT|unissued<LF>",
        },
        "extraction": RULE,
        "sources": sources,
        "corpus": {
            "sha256": digest(corpus),
            "documents": len(records),
            "bytes": len(corpus),
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, required=True)
    modes = parser.add_subparsers(dest="mode", required=True)
    list_mode = modes.add_parser("inventory")
    list_mode.add_argument("--output", type=Path, required=True)
    extract_mode = modes.add_parser("build")
    extract_mode.add_argument("--texts", type=Path, required=True)
    extract_mode.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        index = args.index.read_bytes()
        if args.mode == "inventory":
            published, _ = inventory(index)
            args.output.write_bytes(
                "".join(f"rfc{number}.txt\n" for number in published).encode("ascii")
            )
        else:
            corpus, provenance = build(index, args.texts)
            args.output_dir.mkdir(parents=True, exist_ok=True)
            (args.output_dir / "corpus.jsonl").write_bytes(corpus)
            (args.output_dir / "provenance.json").write_bytes(
                json_bytes(provenance, indent=2)
            )
    except (OSError, ValueError, ElementTree.ParseError) as error:
        parser.exit(1, f"RFC corpus build failed: {error}\n")


if __name__ == "__main__":
    main()
