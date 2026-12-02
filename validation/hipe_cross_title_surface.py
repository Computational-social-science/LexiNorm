"""Score the registered cross-title HIPE comparison on supplied person spans."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

if __package__:
    from . import hipe_issue_locator as issue
    from . import hipe_title_frame as frame
    from .hipe_person_study import (
        SHA256,
        STATUS,
        digest,
        outcome,
        person_spans,
        validate_bbox,
    )
else:
    import hipe_issue_locator as issue
    import hipe_title_frame as frame
    from hipe_person_study import (
        SHA256,
        STATUS,
        digest,
        outcome,
        person_spans,
        validate_bbox,
    )

ARMS = ("copy", "checker", "protected")
UNRESOLVED = ("partial", "illegible", "ambiguous_boundary", "unresolved")


def keyed(raw_records, fields):
    records = {}
    for raw in raw_records:
        record = json.loads(raw)
        key = tuple(record[field] for field in fields)
        if key in records:
            raise ValueError(f"Duplicate evidence record {key}")
        records[key] = (raw, record)
    return records


def mentions_for(selected, rows):
    fields = [row.split("\t") for row in issue.checked_rows(rows)]
    coarse = [(row[0], row[1], "NoSpaceAfter" in row[9].split("|")) for row in fields]
    observed = list(person_spans(coarse, selected["document"]))
    for bounds, person in zip(selected["mentions"], observed):
        if bounds["mention"] != person["mention"]:
            raise ValueError(
                "Registered BIO ordinal differs from the extracted mention"
            )
        annotation = fields[bounds["start"] : bounds["end"]]
        partial = any("partial" in row[9].casefold().split("|") for row in annotation)
        yield {**bounds, **person, "partial": partial}


def overlap(first, second):
    ax, ay, aw, ah = first
    bx, by, bw, bh = second
    width = max(0, min(ax + aw, bx + bw) - max(ax, bx))
    height = max(0, min(ay + ah, by + bh) - max(ay, by))
    return width * height, min(aw * ah, bw * bh)


def read_packet(packet, item, page, image_sha, dimensions, mentions):
    if (
        packet["item"] != item
        or packet["page"] != page
        or packet["reader"] not in ("A", "B")
        or packet["page_image_sha256"] != image_sha
        or packet["dimensions"] != dimensions
    ):
        raise ValueError("Reader packet differs from the registered print image")
    rows = {}
    for row in packet["rows"]:
        mention, status = row["mention"], row["status"]
        reading, box = row.get("reading"), row.get("bbox")
        if type(mention) is not int or mention not in mentions or mention in rows:
            raise ValueError(
                "Reader packet contains an unregistered or duplicate mention"
            )
        if status == "read":
            if (
                not isinstance(reading, str)
                or reading != reading.strip()
                or not any(char.isalnum() for char in reading)
                or not isinstance(box, list)
                or len(box) != 4
                or not validate_bbox(box, dimensions)
            ):
                raise ValueError(
                    "Resolved reading has invalid text or native coordinates"
                )
        elif status not in UNRESOLVED or reading is not None or box is not None:
            raise ValueError("Invalid unresolved reader status or payload")
        rows[mention] = row
    return rows


def agree(first, second):
    if first is None or second is None:
        return {"reading": None, "status": "missing_reader"}
    if first["status"] != "read" or second["status"] != "read":
        return {"reading": None, "status": "reader_unresolved"}
    intersection, smaller = overlap(first["bbox"], second["bbox"])
    if 2 * intersection < smaller:
        return {"reading": None, "status": "different_occurrence"}
    if first["reading"] != second["reading"]:
        return {"reading": None, "status": "reader_disagreement"}
    return {
        "reading": first["reading"],
        "status": "agreed",
        "bbox": first["bbox"],
        "second_bbox": second["bbox"],
    }


def summarize(rows):
    counts = {}
    for arm in ARMS:
        observed = Counter(row["arms"][arm]["outcome"] for row in rows)
        clean = observed["exact_retained"] + observed["clean_harm"]
        unresolved = observed["unresolved"]
        noisy = len(rows) - clean - unresolved
        harm = observed["clean_harm"]
        repairs = observed["different_repaired"]
        delta = repairs - harm
        pending = unresolved if arm == "checker" else 0
        counts[arm] = {
            **{status: observed[status] for status in STATUS if status != "mixed"},
            "resolved_clean": clean,
            "resolved_noisy": noisy,
            "repair_rate": repairs / noisy if noisy else None,
            "harm_rate": harm / clean if clean else None,
            "paired_exact_delta": delta,
            "paired_exact_delta_bounds": [delta - pending, delta + pending],
        }
    return counts


def gates(counts):
    checker = counts["checker"]
    clean, noisy = checker["resolved_clean"], checker["resolved_noisy"]
    unresolved = checker["unresolved"]
    repairs, harm = checker["different_repaired"], checker["clean_harm"]
    acquisition = (
        "PASS" if clean and noisy else "INDETERMINATE" if unresolved else "FAIL"
    )
    result = "INDETERMINATE"
    if harm or (not unresolved and noisy and not repairs):
        result = "FAIL"
    elif not unresolved and repairs:
        result = "PASS"
    return {"acquisition": acquisition, "checker": result}


def linked_page(link, selected, title, article):
    if (
        link["item"] != selected["item"]
        or link["document"] != selected["document"]
        or link["title"] != title
        or link["hipe_git_blob"] != issue.HIPE_BLOB
    ):
        raise ValueError("Issue linkage differs from the reserved item")
    page = link["candidate_page"]
    if (page is not None) != (link["status"] == "LINKED"):
        raise ValueError("Issue linkage status and selected page differ")
    if page is None:
        return None
    pages = {record["page"]: record for record in link["pages"]}
    if (
        not pages
        or len(pages) != len(link["pages"])
        or page not in pages
        or not all(SHA256.fullmatch(record["ocr_sha256"]) for record in pages.values())
    ):
        raise ValueError("Verified issue evidence requires all page OCR digests")
    matches = link["matches"]
    article_text = " ".join(row.split("\t", 1)[0] for row in article)
    ordinals = [ordinal for ordinal, _ in issue.article_blocks(article_text)]
    if [record["block_ordinal"] for record in matches] != ordinals:
        raise ValueError("Page-link fingerprints differ from the input article")
    exclusive, shared, missed = dict.fromkeys(pages, 0), 0, 0
    for match in matches:
        hits = match["pages"]
        if len(hits) != len(set(hits)) or set(hits) - pages.keys():
            raise ValueError("Page-link matches include an unknown or duplicate page")
        if len(hits) == 1:
            exclusive[hits[0]] += 1
        elif hits:
            shared += 1
        else:
            missed += 1
    if (
        exclusive != link["exclusive_by_page"]
        or shared != link["shared"]
        or missed != link["missed"]
        or len(matches) != link["informative_distinct_blocks"]
        or exclusive[page] < issue.MIN_EXCLUSIVE
        or sum(exclusive.values()) != exclusive[page]
    ):
        raise ValueError("Page fingerprints do not uniquely support the selected page")
    return pages[page]


def compare_title(title, selection, article, links, references, images, checker):
    report = {"title": title, "item": None, "source": "no_eligible_item", "rows": []}
    if selection is None:
        return report
    item = selection["item"]
    mentions = list(mentions_for(selection, article))
    verified = None
    report.update(
        item=item,
        source="missing_link",
        total_coarse_person=selection["coarse_people"],
        cap_omitted=selection["cap_omitted"],
    )
    if (item,) in links:
        raw, link = links[item,]
        verified = linked_page(link, selection, title, article)
        report.update(
            source=link["status"],
            issue_url=link["issue_url"],
            link_sha256_lf=digest(raw),
        )
    readers = {}
    for label in ("A", "B"):
        key = item, label
        if key not in references:
            continue
        image = images.get(item)
        if verified is None or image is None:
            raise ValueError(
                "Reader packet requires verified linkage and original image bytes"
            )
        image_sha = hashlib.sha256(image).hexdigest()
        dimensions = [verified["width"], verified["height"]]
        raw, packet = references[key]
        readers[label] = read_packet(
            packet,
            item,
            verified["page"],
            image_sha,
            dimensions,
            {row["mention"] for row in mentions},
        )
        report[f"reader_{label}_sha256_lf"] = digest(raw)
        report["page_image_sha256"] = image_sha
    if verified is not None:
        report["page"] = verified["page"]
        report["page_image_url"] = verified["image_url"]
        report["page_ocr_sha256"] = verified["ocr_sha256"]
    regions = defaultdict(list)
    for row in mentions:
        number = row["mention"]
        readings = {label: readers.get(label, {}).get(number) for label in ("A", "B")}
        reference = agree(readings["A"], readings["B"])
        if verified is None or row["partial"]:
            status = "missing_link" if verified is None else "source_partial"
            reference = {"reading": None, "status": status}
        if reference["reading"] is not None:
            regions[tuple(reference["bbox"])].append(number)
        original = row["observed"]
        predictions = (original, checker(original), original)
        report["rows"].append(
            {
                **row,
                **reference,
                "reader_statuses": {
                    label: r["status"] if r else None for label, r in readings.items()
                },
                "arms": {
                    arm: {
                        "result": value,
                        "outcome": outcome(value, original, reference["reading"]),
                    }
                    for arm, value in zip(ARMS, predictions, strict=True)
                },
            }
        )
    report["shared_primary_boxes"] = [
        {"bbox": list(box), "mentions": numbers}
        for box, numbers in sorted(regions.items())
        if len(numbers) > 1
    ]
    return report


def run(tsv, frame_raw, link_records, reader_records, images, checker, engine_hashes):
    reserved = json.loads(frame_raw)
    if reserved != frame.run_frame(tsv):
        raise ValueError("Title frame differs from the preregistered selection")
    articles = dict(issue.documents(tsv))
    links = keyed(link_records, ("item",))
    references = keyed(reader_records, ("item", "reader"))
    held = set(reserved["selected_title_ids"])
    titles = [entry for entry in reserved["titles"] if entry["title"] in held]
    selected = {entry["selected"]["item"] for entry in titles if entry["selected"]}
    if (
        any(item not in selected for (item,) in links)
        or any(
            item not in selected or label not in ("A", "B")
            for item, label in references
        )
        or images.keys() - selected
    ):
        raise ValueError("An evidence input is outside the registered frame")
    results = []
    for entry in titles:
        selection = entry["selected"]
        article = articles[selection["item"]] if selection else []
        title = compare_title(
            entry["title"], selection, article, links, references, images, checker
        )
        title["counts"] = summarize(title["rows"])
        results.append(title)
    counts = summarize([row for title in results for row in title["rows"]])
    return {
        "version": 1,
        "bindings": {
            "hipe_git_blob": issue.HIPE_BLOB,
            "frame_sha256_lf": digest(frame_raw),
            "checker_engine_sha256": engine_hashes,
        },
        "scope": "surface fidelity given the supplied BIO spans",
        "counts": counts,
        "gates": gates(counts),
        "by_title": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("tsv", "frame", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--link", type=Path, action="append", default=[])
    parser.add_argument("--reference", type=Path, action="append", default=[])
    parser.add_argument("--image", metavar="ITEM=PATH", action="append", default=[])
    parser.add_argument("--data-dir", type=Path, default=Path(".local-data"))
    args = parser.parse_args()
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("Use a fresh output path in an existing directory")
    try:
        from lexinorm_software_context import validate_environment

        from spelling_checker import SpellingChecker

        _, hashes = validate_environment(args.data_dir)
        checker = SpellingChecker(args.data_dir)
        images = {}
        for value in args.image:
            item, separator, path = value.partition("=")
            if not separator or not item or not path or item in images:
                raise ValueError("Each original image is supplied once as ITEM=PATH")
            images[item] = Path(path).read_bytes()
        report = run(
            args.tsv.read_bytes(),
            args.frame.read_bytes(),
            [p.read_bytes() for p in args.link],
            [p.read_bytes() for p in args.reference],
            images,
            checker.correct_text,
            hashes,
        )
        with args.output.open("xb") as stream:
            stream.write(
                (
                    json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True)
                    + "\n"
                ).encode("utf-8")
            )
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
