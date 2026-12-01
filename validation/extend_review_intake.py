"""Extend a blank, unsealed review packet with separately source-verified MERGE windows."""

import argparse
import csv
import io
import json
import random
import re
import tempfile
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

from lexinorm_paired import HASH, REGISTERED_COUNTS, digest
from lexinorm_review import SHEET_FIELDS, inspect

KIT = ("custodian-key.json", "reviewer-A.csv", "reviewer-B.csv")
GITHUB = re.compile(r"/([^/]+/[^/]+)/blob/([0-9a-f]{40})/(.+)")


def require(test, detail):
    if not test:
        raise ValueError(detail)


def hash_text(value):
    return digest(value.encode("utf-8"))


def json_bytes(value):
    return (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def source(url):
    parts = urlsplit(url)
    match = GITHUB.fullmatch(parts.path)
    require(
        parts.scheme == "https"
        and parts.netloc == "github.com"
        and not parts.query
        and match
        and re.fullmatch(r"L[1-9][0-9]*", parts.fragment),
        "Expected an immutable GitHub line locator",
    )
    return match[1].lower(), match[2], match[3]


def pinned_terms(url, repository, revision):
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.query:
        return False
    prefix = f"/{repository}/"
    if parts.netloc == "github.com":
        prefix += "blob/"
    elif parts.netloc != "raw.githubusercontent.com":
        return False
    full = prefix + revision + "/"
    return parts.path.lower().startswith(full) and len(parts.path) > len(full)


def merge_family(before, after):
    offset = next((i for i, (a, b) in enumerate(zip(before, after)) if a != b), -1)
    require(
        offset > 0
        and before[offset] == " "
        and before[:offset] + before[offset + 1 :] == after,
        "Expected exactly one interior ASCII space deletion",
    )
    left = re.search(r"(?<![\w'’-])[a-z]+\Z", before[:offset])
    right = re.match(r"[a-z]+(?![\w'’-])", before[offset + 1 :])
    require(left and right, "Expected lowercase ASCII focal tokens")
    pair = (left[0] + " " + right[0], left[0] + right[0])
    return hash_text("|".join(sorted(pair)))


def csv_bytes(rows):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=SHEET_FIELDS)
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8")


def prepare(prior, extension, excluded):
    key, sheet_a, sheet_b = (prior[n] for n in KIT)
    inspect(key, sheet_a, sheet_b)
    history = json.loads(key)
    sheets = [
        list(csv.DictReader(io.StringIO(s.decode("utf-8-sig"), newline="")))
        for s in (sheet_a, sheet_b)
    ]
    require(
        all(
            not any(row[k] for k in SHEET_FIELDS[3:]) for rows in sheets for row in rows
        ),
        "Use the original blank packet. Returned reviews must stay with their original version",
    )
    rows = {row["case_id"]: row for row in sheets[0]}
    payload = json.loads(extension)
    exclusion = json.loads(excluded)
    require(payload["prior_witness_sha256"] == digest(key), "Prior witness differs")
    require(
        payload["exclusions_sha256"] == digest(excluded), "Exclusion ledger differs"
    )
    require(payload["candidates"], "Extension has no new candidates")
    occupied = {k: set(exclusion[k]) for k in ("source_groups", "families", "windows")}
    for group in ("families", "windows"):
        require(all(HASH.fullmatch(h) for h in occupied[group]), "Bad exclusion digest")
    old = history["cases"]
    require(
        Counter(r["screening_stratum"] for r in old)["merge"]
        + len(payload["candidates"])
        <= REGISTERED_COUNTS["merge"],
        "MERGE reservation quota exceeded",
    )
    blocks = {r["block"] for r in old}
    owners = {}
    for row in old:
        group = row["source_group"].lower()
        require(
            owners.setdefault(group, row["block"]) == row["block"],
            "Prior source reused across blocks",
        )
        occupied["source_groups"].add(group)
        occupied["families"].add(row["family_sha256"])
        occupied["windows"].update((row["input_sha256"], row["target_sha256"]))
    for candidate in payload["candidates"]:
        original, corrected = candidate["original_window"], candidate["target_window"]
        p, c = (source(candidate[k]) for k in ("provenance_start", "upstream_witness"))
        require(
            p[0] == c[0] == candidate["source_group"].lower()
            and p[1] != c[1]
            and p[2] == c[2],
            "Edit must bind two revisions of one canonical source file",
        )
        family = merge_family(original, corrected)
        hashes = (hash_text(original), hash_text(corrected))
        require(family == candidate["family_sha256"], "Focal family differs")
        require(
            p[0] not in occupied["source_groups"]
            and family not in occupied["families"]
            and not occupied["windows"].intersection(hashes),
            "Source, family or window reused",
        )
        terms = candidate["recorded_terms"]
        require(
            pinned_terms(terms["url"], p[0], p[1])
            and HASH.fullmatch(terms["sha256"])
            and terms["spdx"],
            "Missing pinned terms witness",
        )
        require(
            all(
                HASH.fullmatch(candidate[k])
                for k in ("parent_file_sha256", "child_file_sha256")
            ),
            "Missing source file digests",
        )
        case_id = "LX-" + hash_text(candidate["provenance_start"] + "|" + family)[:14]
        block = "M-" + case_id[3:]
        require(case_id not in rows and block not in blocks, "Duplicate identifier")
        old.append(
            {
                "id": case_id,
                "block": block,
                "screening_stratum": "merge",
                "input_sha256": hashes[0],
                "target_sha256": hashes[1],
                "family_sha256": family,
                "source_group": p[0],
                "provenance_start": candidate["provenance_start"],
                "upstream_witness": candidate["upstream_witness"],
                "recorded_terms": terms,
                "source_record_sha256": digest(json_bytes(candidate)),
            }
        )
        rows[case_id] = dict(
            zip(
                SHEET_FIELDS,
                (case_id, original, candidate["provenance_start"], "", "", ""),
            )
        )
        blocks.add(block)
        occupied["source_groups"].add(p[0])
        occupied["families"].add(family)
        occupied["windows"].update(hashes)
    history["blocks"] = len(blocks)
    history["extension_inputs"] = {
        **{n: digest(prior[n]) for n in KIT},
        "manifest": digest(extension),
        "exclusions": digest(excluded),
    }
    blobs = {KIT[0]: json_bytes(history)}
    for i in (1, 2):
        order = list(rows.values())
        random.Random(digest(blobs[KIT[0]]) + KIT[i]).shuffle(order)
        blobs[KIT[i]] = csv_bytes(order)
        if i == 2 and blobs[KIT[i]] == blobs[KIT[1]]:
            blobs[KIT[2]] = csv_bytes(order[1:] + order[:1])
    require(blobs[KIT[1]] != blobs[KIT[2]], "Review sheets need distinct orders")
    summary, _ = inspect(*(blobs[n] for n in KIT))
    summary["sha256"] = {n: digest(blobs[n]) for n in KIT}
    return blobs | {
        "intake-summary.json": json_bytes(summary),
        "REVIEW.md": prior["REVIEW.md"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("prior", "manifest", "exclusions", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Output must be a fresh private directory")
    try:
        prior = {n: (args.prior / n).read_bytes() for n in (*KIT, "REVIEW.md")}
        blobs = prepare(prior, args.manifest.read_bytes(), args.exclusions.read_bytes())
        with tempfile.TemporaryDirectory(dir=args.output.parent) as temp:
            staged = Path(temp) / "packet"
            staged.mkdir()
            for name, content in blobs.items():
                (staged / name).write_bytes(content)
            if args.output.exists():
                raise FileExistsError("Output exists")
            staged.rename(args.output)
        print(blobs["intake-summary.json"].decode())
    except (OSError, KeyError, TypeError, ValueError, csv.Error) as exc:
        parser.exit(2, f"Cannot extend intake: {exc}\n")


if __name__ == "__main__":
    main()
