"""Freeze the cross-title HIPE person sample and link its items to LOC scans."""

import argparse
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

if __package__:
    from . import hipe_issue_locator as issue
else:
    import hipe_issue_locator as issue

ITEM = re.compile(
    r"(?P<title>(?:[a-z]{2})?[0-9]{8,10})-"
    r"(?P<date>[0-9]{4}-[0-9]{2}-[0-9]{2})-(?P<edition>[a-z])-i[0-9]+"
)
GAZETTE = "sn83030483"
TITLE_CAP = 2
PERSON_MIN = 3
PERSON_CAP = 8


def source_fields(item):
    match = ITEM.fullmatch(item)
    return match.groupdict() if match else None


def person_coordinates(rows):
    tags = (row.split("\t", 2)[1] for row in issue.checked_rows(rows))
    return [
        {"mention": mention, "start": start, "end": end}
        for mention, start, end, category in issue.bio_spans(tags)
        if category == "pers"
    ]


def title_frame(documents):
    titles = {}
    excluded = {"gazette": 0, "identifier_outside_loc_format": 0}
    seen = set()
    for document, (item, rows) in enumerate(documents):
        if item in seen:
            raise ValueError("Repeated HIPE item")
        seen.add(item)
        source = source_fields(item)
        if not source:
            excluded["identifier_outside_loc_format"] += 1
            continue
        title = source["title"]
        if title == GAZETTE:
            excluded["gazette"] += 1
            continue
        group = titles.setdefault(
            title,
            {
                "title": title,
                "reserved": len(titles) < TITLE_CAP,
                "items": [],
                "selected": None,
            },
        )
        people = person_coordinates(rows)
        record = {"item": item, "document": document, "coarse_people": len(people)}
        group["items"].append(record)
        if (
            group["reserved"]
            and group["selected"] is None
            and len(people) >= PERSON_MIN
        ):
            group["selected"] = {
                **record,
                "cap_omitted": max(len(people) - PERSON_CAP, 0),
                "mentions": people[:PERSON_CAP],
            }
    return {
        "total_items": len(seen),
        "excluded_items": excluded,
        "titles": list(titles.values()),
        "selected_title_ids": list(titles)[:TITLE_CAP],
    }


def run_frame(tsv):
    issue.check_blob(tsv)
    return {
        "version": 1,
        "hipe_commit": issue.HIPE_COMMIT,
        "hipe_path": issue.HIPE_PATH,
        "hipe_git_blob": issue.HIPE_BLOB,
        **title_frame(issue.documents(tsv)),
    }


def compare(article, texts):
    windows = {page: issue.page_windows(text) for page, text in texts.items()}
    exclusive = dict.fromkeys(windows, 0)
    shared = missed = 0
    matches = []
    for ordinal, block in issue.article_blocks(article):
        hits = [page for page, page_blocks in windows.items() if block in page_blocks]
        if len(hits) == 1:
            exclusive[hits[0]] += 1
        elif hits:
            shared += 1
        else:
            missed += 1
        matches.append({"block_ordinal": ordinal, "pages": hits})
    candidates = [page for page, count in exclusive.items() if count > 0]
    chosen = None
    if len(candidates) > 1:
        status = "CONFLICTING_PAGES"
    elif candidates and exclusive[candidates[0]] >= issue.MIN_EXCLUSIVE:
        status, chosen = "LINKED", candidates[0]
    else:
        status = "INSUFFICIENT_BLOCKS"
    return {
        "status": status,
        "candidate_page": chosen,
        "informative_distinct_blocks": len(matches),
        "exclusive_by_page": exclusive,
        "shared": shared,
        "missed": missed,
        "matches": matches,
    }


def one_resource(resources, mime):
    matches = [entry for entry in resources if entry.get("mimetype") == mime]
    return matches[0] if len(matches) == 1 else {}


def loc_pages(metadata, source):
    fields = metadata["item"]
    if (
        fields["number_lccn"] != [source["title"]]
        or fields["date"] != source["date"]
        or fields["number_edition"] != ["1"]
    ):
        raise ValueError("The LOC record differs from the registered issue")
    (edition,) = metadata["resources"]
    if not edition["files"]:
        raise ValueError("The LOC issue inventory contains no pages")
    for number, entries in enumerate(edition["files"], 1):
        image = one_resource(entries, "image/jp2")
        ocr = one_resource(entries, "text/plain")
        yield {
            "page": str(number),
            "image_url": image.get("url"),
            "iiif_info_url": image.get("info"),
            "width": image.get("width"),
            "height": image.get("height"),
            "ocr_url": ocr.get("fulltext_service"),
            "ocr_sha256": None,
        }


def read_page_text(directory, page):
    response = directory / f'{page["page"]}.json'
    if not response.is_file() or not page["ocr_url"] or not page["image_url"]:
        return None
    (segment,) = parse_qs(urlsplit(page["ocr_url"]).query)["segment"]
    if Path(segment).stem != Path(urlsplit(page["image_url"]).path).stem:
        raise ValueError("Page OCR and image locators name different scans")
    record = json.loads(response.read_bytes())
    if set(record) != {segment}:
        raise ValueError("Page OCR response differs from the bound page")
    text = record[segment]["full_text"]
    if not issue.normalized(text):
        return None
    page["ocr_sha256"] = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return text


def run_link(tsv, item, directory):
    frame = run_frame(tsv)
    selections = {
        group["selected"]["item"]: group["selected"]
        for group in frame["titles"]
        if group["selected"] is not None
    }
    if item not in selections:
        raise ValueError("The item is outside the reserved cross-title frame")
    chosen = selections[item]
    source = source_fields(item)
    result = {
        "version": 1,
        "item": item,
        "document": chosen["document"],
        "title": source["title"],
        "hipe_git_blob": issue.HIPE_BLOB,
        "issue_url": None,
        "issue_metadata_sha256": None,
        "candidate_page": None,
        "pages": [],
    }
    if source["edition"] != "a":
        return {**result, "status": "UNMAPPED_EDITION"}
    result["issue_url"] = (
        f'https://www.loc.gov/item/{source["title"]}/{source["date"]}/ed-1/'
    )
    metadata_path = directory / "issue.json"
    if not metadata_path.is_file():
        return {**result, "status": "MISSING_ISSUE"}
    raw = metadata_path.read_bytes()
    result["issue_metadata_sha256"] = hashlib.sha256(raw).hexdigest()
    result["pages"] = list(loc_pages(json.loads(raw), source))
    texts = {}
    for page in result["pages"]:
        text = read_page_text(directory, page)
        if text is not None:
            texts[page["page"]] = text
    if len(texts) != len(result["pages"]):
        return {**result, "status": "MISSING_PAGE"}
    _, rows = next(
        (document, rows) for document, rows in issue.documents(tsv) if document == item
    )
    article = " ".join(row.split("\t", 1)[0] for row in issue.checked_rows(rows))
    return {**result, **compare(article, texts)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tsv", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--frame", action="store_true")
    mode.add_argument("--item")
    parser.add_argument("--page-dir", type=Path)
    args = parser.parse_args()
    try:
        tsv = args.tsv.read_bytes()
        if args.frame:
            report = run_frame(tsv)
        else:
            if args.page_dir is None:
                raise ValueError("Supply the LOC issue directory")
            report = run_link(tsv, args.item, args.page_dir)
        with args.output.open("xb") as stream:
            stream.write((json.dumps(report, indent=2, sort_keys=True) + "\n").encode())
    except (OSError, KeyError, TypeError, ValueError) as err:
        parser.exit(2, f"HIPE cross-title frame failed: {err}\n")


if __name__ == "__main__":
    main()
