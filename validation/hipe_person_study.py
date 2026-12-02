"""Score surface fidelity on independently read HIPE person occurrences."""

import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

if __package__:
    from . import hipe_issue_locator as issue
    from .ajmc_prefix_trim import last_lexical
    from .ajmc_span_locator import TOKEN
else:
    import hipe_issue_locator as issue
    from ajmc_prefix_trim import last_lexical
    from ajmc_span_locator import TOKEN

CAP = issue.PERSON_CAP
PAGE = "1"
ARMS = ("copy", "checker", "last_word")
STATUS = (
    "exact_retained",
    "clean_harm",
    "different_repaired",
    "different_changed_wrong",
    "different_unchanged",
    "unresolved",
    "mixed",
)
SHA256 = re.compile(r"[a-f0-9]{64}")


def digest(data):
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def coarse_rows(tsv, item):
    for line in issue.item_rows(tsv, item):
        fields = line.split("\t")
        if not fields[0].strip():
            raise ValueError("The selected item contains an empty token field")
        yield fields[0], fields[1], "NoSpaceAfter" in fields[9].split("|")


def person_spans(rows, document=0):
    for mention, start, end, kind in issue.bio_spans(row[1] for row in rows):
        if kind != "pers":
            continue
        surface = [rows[start][0]]
        for index in range(start + 1, end):
            if not rows[index - 1][2]:
                surface.append(" ")
            surface.append(rows[index][0])
        yield {"document": document, "mention": mention, "observed": "".join(surface)}


def extract_capped(tsv, item=issue.ITEM):
    """Read only the pinned item's literal coarse tags, tokens and spacing flags."""
    issue.check_blob(tsv)
    people = list(person_spans(list(coarse_rows(tsv, item)), issue.ITEM_ORDINALS[item]))
    return {"total_coarse_person": len(people), "rows": people[:CAP]}


def verify_link(tsv, raw, item=issue.ITEM):
    record = json.loads(raw)
    page = record["candidate_page"]
    if (
        record["version"] != 1
        or record["hipe_git_blob"] != issue.HIPE_BLOB
        or record["hipe_path"] != issue.HIPE_PATH
        or record["hipe_commit"] != issue.HIPE_COMMIT
        or record["item"] != item
        or record.get("document", 0) != issue.ITEM_ORDINALS[item]
        or page not in issue.PAGES
        or (item == issue.ITEM and page != PAGE)
        or set(record["page_ocr_sha256"]) != set(issue.PAGES)
        or not all(
            SHA256.fullmatch(value) for value in record["page_ocr_sha256"].values()
        )
    ):
        raise ValueError("Published HIPE page linkage has different source bindings")
    article = " ".join(issue.item_tokens(tsv, item))
    fingerprints = [number for number, _ in issue.article_blocks(article)]
    matches = record["matches"]
    if [m["block_ordinal"] for m in matches] != fingerprints:
        raise ValueError("Page linkage block ordinals differ from the selected item")
    exclusive, shared, missed = dict.fromkeys(issue.PAGES, 0), 0, 0
    for match in matches:
        hits = match["pages"]
        if hits != [page for page in issue.PAGES if page in hits]:
            raise ValueError("Invalid page identities in the linkage evidence")
        if len(hits) == 1:
            exclusive[hits[0]] += 1
        elif hits:
            shared += 1
        else:
            missed += 1
    if (
        exclusive != record["exclusive_by_page"]
        or shared != record["shared"]
        or missed != record["missed"]
        or record["informative_distinct_blocks"] != len(matches)
        or exclusive[page] < issue.MIN_EXCLUSIVE
        or sum(exclusive.values()) != exclusive[page]
    ):
        raise ValueError("Linkage report does not support the held page")
    return record


def validate_bbox(bbox, dimensions):
    x, y, width, height = bbox
    return (
        all(type(value) is int for value in bbox)
        and x >= 0
        and y >= 0
        and width > 0
        and height > 0
        and x + width <= dimensions[0]
        and y + height <= dimensions[1]
    )


def references(packet, selected, page_link_hash, item=issue.ITEM, page=PAGE):
    digests = (
        packet["page_image_sha256"],
        packet["primary_reference_sha256_lf"],
        packet["second_reference_sha256_lf"],
    )
    dimensions = packet["dimensions"]
    if (
        packet["version"] != 1
        or packet["hipe_git_blob"] != issue.HIPE_BLOB
        or packet["item"] != item
        or packet["page"] != page
        or packet["page_link_sha256_lf"] != page_link_hash
        or not all(SHA256.fullmatch(value) for value in digests)
        or digests[1] == digests[2]
        or len(dimensions) != 2
        or any(type(value) is not int or value <= 0 for value in dimensions)
        or packet["total_coarse_person"] != selected["total_coarse_person"]
        or len(packet["rows"]) != len(selected["rows"])
    ):
        raise ValueError("Print reference has different source bindings or census")
    for expected, actual in zip(selected["rows"], packet["rows"], strict=True):
        if any(actual[field] != value for field, value in expected.items()):
            raise ValueError("Print reference does not match the capped BIO sequence")
        stat, agreement = actual["status"], actual["reader_agreement"]
        reading, bbox = actual["reading"], actual["bbox"]
        if stat == "unresolved" and agreement == "unresolved":
            if reading is not None or bbox is not None:
                raise ValueError("An unresolved witness must omit its reading and box")
        elif (
            stat not in ("equal", "different")
            or agreement != "agree"
            or not isinstance(reading, str)
            or not reading.strip()
            or not isinstance(bbox, list)
            or len(bbox) != 4
            or not validate_bbox(bbox, dimensions)
            or (stat == "equal") != (reading == expected["observed"])
        ):
            raise ValueError(
                "Resolved print witness has invalid evidence or reader agreement"
            )
    return packet["rows"]


def last_word(observed):
    spans = list(TOKEN.finditer(observed))
    start, end = last_lexical(observed, spans[0].start(), spans[-1].end())
    return observed[start:end]


def outcome(prediction, observed, reading):
    if reading is None:
        return "unresolved"
    if reading == observed:
        return "exact_retained" if prediction == reading else "clean_harm"
    if prediction == reading:
        return "different_repaired"
    return (
        "different_unchanged" if prediction == observed else "different_changed_wrong"
    )


def score_rows(rows, checker):
    records = []
    for ref in rows:
        observed, reading = ref["observed"], ref["reading"]
        words = (
            0
            if reading is None
            else sum(
                any(char.isalnum() for char in token.group())
                for token in TOKEN.finditer(reading)
            )
        )
        kind = "unresolved" if words == 0 else "single" if words == 1 else "multi"
        comparisons = (observed, checker(observed), last_word(observed))
        records.append(
            {
                **{
                    key: ref[key]
                    for key in (
                        "document",
                        "mention",
                        "observed",
                        "reading",
                        "bbox",
                        "status",
                    )
                },
                "shape": kind,
                "arms": {
                    arm: {
                        "result": result,
                        "outcome": outcome(result, observed, reading),
                    }
                    for arm, result in zip(ARMS, comparisons, strict=True)
                },
            }
        )
    return records


def totals(records):
    result = {}
    for arm in ARMS:
        counts = Counter(row["arms"][arm]["outcome"] for row in records)
        different = sum(
            counts[stat]
            for stat in (
                "different_repaired",
                "different_changed_wrong",
                "different_unchanged",
            )
        )
        result[arm] = {
            **{stat: counts[stat] for stat in STATUS},
            "naturally_different": different,
            "repair_rate": (
                counts["different_repaired"] / different if different else None
            ),
        }
    return result


def distinct_rows(records):
    groups = defaultdict(list)
    for record in records:
        if record["bbox"] is not None:
            groups[tuple(record["bbox"])].append(record)
    distinct, conflicts = [], []
    for box, group in sorted(groups.items()):
        if len({(r["reading"], r["shape"]) for r in group}) != 1:
            raise ValueError("One physical box carries incompatible print witnesses")
        arms = {}
        for arm in ARMS:
            outcomes = {r["arms"][arm]["outcome"] for r in group}
            arms[arm] = {
                "outcome": next(iter(outcomes)) if len(outcomes) == 1 else "mixed"
            }
        mixed = [arm for arm in ARMS if arms[arm]["outcome"] == "mixed"]
        if mixed:
            conflicts.append(
                {
                    "bbox": box,
                    "mentions": [r["mention"] for r in group],
                    "mixed_arms": mixed,
                }
            )
        distinct.append({"shape": group[0]["shape"], "arms": arms})
    return distinct, conflicts


def summarize(records):
    distinct, conflicts = distinct_rows(records)
    return {
        "rows": records,
        "occurrences": len(records),
        "resolved_distinct_boxes": len(distinct),
        "conflicts": conflicts,
        "counts": totals(records),
        "distinct_counts": totals(distinct),
        "by_shape": {
            shape: totals([row for row in records if row["shape"] == shape])
            for shape in ("single", "multi", "unresolved")
        },
    }


def checker_gate(counts):
    checker = counts["checker"]
    clean = checker["exact_retained"] + checker["clean_harm"]
    noisy = checker["naturally_different"]
    repaired = checker["different_repaired"]
    harmed = checker["clean_harm"]
    if harmed or (noisy and not repaired):
        status = "FAIL"
    elif not clean or not noisy:
        status = "INDETERMINATE"
    else:
        status = "PASS"
    return {
        "status": status,
        "resolved_clean": clean,
        "resolved_noisy": noisy,
        "clean_harmed": harmed,
        "noisy_repaired": repaired,
        "unresolved": checker["unresolved"],
    }


def run(tsv, reference_raw, link_raw, checker, engine_hashes, item=issue.ITEM):
    selected = extract_capped(tsv, item)
    link = verify_link(tsv, link_raw, item)
    page = link["candidate_page"]
    packet = json.loads(reference_raw)
    reviewed = references(packet, selected, digest(link_raw), item, page)
    summary = summarize(score_rows(reviewed, checker))
    return {
        "version": 1,
        "bindings": {
            "item": item,
            "page": page,
            "hipe_git_blob": issue.HIPE_BLOB,
            "page_ocr_sha256": link["page_ocr_sha256"][page],
            "page_image_sha256": packet["page_image_sha256"],
            "page_link_sha256_lf": digest(link_raw),
            "reference_sha256_lf": digest(reference_raw),
            "checker_engine_sha256": engine_hashes,
        },
        "total_coarse_person": selected["total_coarse_person"],
        "review_cap": CAP,
        **summary,
        "gate": checker_gate(summary["counts"]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("tsv", "reference", "page-link", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--item", choices=issue.ITEM_ORDINALS, default=issue.ITEM)
    parser.add_argument("--data-dir", type=Path, default=Path(".local-data"))
    args = parser.parse_args()
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("Use a fresh output path in an existing directory")
    try:
        from lexinorm_software_context import validate_environment

        from spelling_checker import SpellingChecker

        _, hashes = validate_environment(args.data_dir)
        checker = SpellingChecker(args.data_dir)
        report = run(
            args.tsv.read_bytes(),
            args.reference.read_bytes(),
            args.page_link.read_bytes(),
            checker.correct_text,
            hashes,
            item=args.item,
        )
        with args.output.open("xb") as stream:
            stream.write(
                (
                    json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True)
                    + "\n"
                ).encode()
            )
    except (OSError, KeyError, TypeError, ValueError) as err:
        parser.exit(2, f"HIPE person replay failed: {err}\n")


if __name__ == "__main__":
    main()
