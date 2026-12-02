"""Reserve BLN600 titles using metadata and a provider-verified archive."""

import argparse
import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import date
from html import unescape
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE_SIZE = 68051422
ARCHIVE_MD5 = "59fda268d1f13d38a1d17754670a3ae5"
README_MD5 = "a0f41f21f152c8aba350be047eaba2ad"
LICENSE_MD5 = "c70f85fe39eb601f25b595299c688bfd"
SOURCE_DOI = "10.15131/shef.data.25439023.v2"
SEED = "lexinorm-bln600-v2-title-reservation-v1"
KINDS = {"OCR Text": "ocr", "Ground Truth": "reference", "Images": "image"}
SHORT_ID = re.compile("[0-9]{10}")
FULL_ID = re.compile("[A-Z]{1,2}([0-9]{10})")
TITLE_ALIASES = {"lloyd s weekly london newspaper": "lloyd s weekly newspaper"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def bind_json(value):
    return digest(json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8"))


def title_key(title):
    key = " ".join(
        re.findall(
            r"[^\W_]+", unicodedata.normalize("NFKC", unescape(title)).casefold()
        )
    )
    return TITLE_ALIASES.get(key, key)


def title_order(title):
    return digest(f"{SEED}\n{title}".encode("utf-8")), title


def inventory(members, records):
    paths = {kind: defaultdict(list) for kind in KINDS.values()}
    for member in members:
        if member.is_dir():
            continue
        name = PurePosixPath(member.filename)
        if len(name.parts) == 1 and name.name in {
            "metadata.json",
            "readme.md",
            "LICENSE",
        }:
            continue
        if len(name.parts) != 2 or name.parts[0] not in KINDS:
            raise ValueError("Unexpected archive file path")
        kind = KINDS[name.parts[0]]
        extensions = {".tif", ".tiff", ".jpg", ".jpeg"} if kind == "image" else {".txt"}
        if not SHORT_ID.fullmatch(name.stem) or name.suffix.lower() not in extensions:
            raise ValueError("Unexpected document filename")
        paths[kind][name.stem].append((member.filename, member.file_size, member.CRC))
    metadata = defaultdict(list)
    for row in records:
        short = row["short_id"]
        full = FULL_ID.fullmatch(row["doc_id"])
        title = unescape(row["publication"])
        key = title_key(title)
        date_text = row["date"]
        if (
            not isinstance(title, str)
            or not key
            or not full
            or full[1] != short
            or not re.fullmatch(r"[0-9]{8}", date_text)
        ):
            raise ValueError("Invalid Gale alias or publication metadata")
        issue_date = date.fromisoformat(
            f"{date_text[:4]}-{date_text[4:6]}-{date_text[6:]}"
        ).isoformat()
        metadata[short].append((row["doc_id"], title, key, issue_date))
    counts = {
        kind: {
            "files": sum(map(len, ids.values())),
            "distinct_ids": len(ids),
            "duplicate_ids": sum(len(group) > 1 for group in ids.values()),
        }
        for kind, ids in {"metadata": metadata, **paths}.items()
    }
    groups = defaultdict(list)
    missing = Counter()
    ambiguous = 0
    ids = set(metadata).union(*(set(by_id) for by_id in paths.values()))
    for short in sorted(ids):
        candidates = [mapping.get(short, []) for mapping in (metadata, *paths.values())]
        for kind, entries in zip(("metadata", *paths), candidates, strict=True):
            if not entries:
                missing[kind] += 1
        if any(len(entries) > 1 for entries in candidates):
            ambiguous += 1
        if all(len(entries) == 1 for entries in candidates):
            full, title, key, issue_date = candidates[0][0]
            groups[key].append(
                (short, full, title, issue_date, *(c[0] for c in candidates[1:]))
            )
    titles_by_date = defaultdict(set)
    for title, records in groups.items():
        for row in records:
            titles_by_date[row[3]].add(title)
    return groups, {
        "member_counts": counts,
        "missing_ids_by_side": {name: missing[name] for name in ("metadata", *paths)},
        "ambiguous_id_groups": ambiguous,
        "distinct_short_ids": len(ids),
        "dates_shared_across_title_families": sum(
            len(titles) > 1 for titles in titles_by_date.values()
        ),
    }


def reserve(groups):
    ordered = sorted(groups, key=title_order)
    by_title = []
    for index, key in enumerate(ordered):
        rows = groups[key]
        issue_counts = Counter(row[3] for row in rows)
        by_title.append(
            {
                "title": key,
                "display_titles": sorted({row[2] for row in rows}),
                "partition": "holdout" if index < len(ordered) // 2 else "other",
                "paired_excerpts": len(rows),
                "title_date_groups": len(issue_counts),
                "title_dates_with_multiple_ids": sum(
                    n > 1 for n in issue_counts.values()
                ),
                "earliest_issue_date": min(issue_counts),
                "latest_issue_date": max(issue_counts),
                "inventory_sha256": bind_json(rows),
            }
        )
    return by_title


def id_matches(source_ids, groups):
    known = {alias for group in groups.values() for row in group for alias in row[:2]}
    source_tokens = {
        token.upper()
        for line in source_ids
        for token in re.findall(r"[A-Za-z0-9]+", line)
    }
    return len(known & source_tokens)


def lineage(groups):
    root = ROOT / ".local-data"
    comparisons = {}
    for label, path in (
        ("acl_development", root / "acl-development/source_files.txt"),
        ("acl_test", root / "spacing-factorial/test/source_files.txt"),
        ("icdar_en1", root / "icdar-2019-intake/english-members.json"),
    ):
        payload = path.read_bytes()
        identifiers = (
            [member["path"] for member in json.loads(payload)]
            if path.suffix == ".json"
            else payload.decode("utf-8-sig").splitlines()
        )
        comparisons[label] = {
            "input_sha256_lf": digest(payload.replace(b"\r\n", b"\n")),
            "distinct_locators": len(set(identifiers)),
            "matching_literal_gale_aliases": id_matches(identifiers, groups),
        }
    return comparisons


def frame(path):
    # Imported here so basic inventory tests do not need the AES reader.
    import pyzipper

    with path.open("rb") as raw:
        md5 = hashlib.md5()
        sha = hashlib.sha256()
        size = 0
        while block := raw.read(1024 * 1024):
            md5.update(block)
            sha.update(block)
            size += len(block)
        if size != ARCHIVE_SIZE or md5.hexdigest() != ARCHIVE_MD5:
            raise ValueError("Archive size or provider MD5 mismatch")
        raw.seek(0)
        with pyzipper.AESZipFile(raw) as archive:
            metadata, readme, licence = [
                archive.read(name, pwd=b"BLN600")
                for name in ("metadata.json", "readme.md", "LICENSE")
            ]
            names = archive.infolist()
        if hashlib.md5(readme).hexdigest() != README_MD5:
            raise ValueError("Archived readme differs from the companion file")
        if hashlib.md5(licence).hexdigest() != LICENSE_MD5:
            raise ValueError("Archived licence differs from the companion file")
        groups, integrity = inventory(names, json.loads(metadata))
    titles = reserve(groups)
    held = [entry for entry in titles if entry["partition"] == "holdout"]
    return {
        "version": SEED,
        "source_doi": SOURCE_DOI,
        "figshare_file_id": 49365928,
        "archive": {
            "size": size,
            "provider_md5": md5.hexdigest(),
            "sha256": sha.hexdigest(),
            "central_entries": len(names),
        },
        "metadata_sha256": digest(metadata),
        "inventory": integrity,
        "titles": titles,
        "holdout": {
            "title_groups": len(held),
            "title_date_groups": sum(t["title_date_groups"] for t in held),
            "paired_excerpts": sum(t["paired_excerpts"] for t in held),
        },
        "lineage_locator_comparisons": lineage(groups),
        "source_crosswalk": "OPEN",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = frame(args.archive)
    with args.output.open("x", encoding="utf-8", newline="\n") as output:
        output.write(
            json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        )


if __name__ == "__main__":
    main()
