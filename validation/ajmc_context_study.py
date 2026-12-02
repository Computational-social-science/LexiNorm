"""Compare masked same-line and line-start locators on registered AjMC pages."""

import argparse
import json
from collections import defaultdict
from pathlib import Path

if __package__:
    from . import ajmc_span_locator as prior
    from . import verify_ajmc_span_locator as independent
    from .ajmc_context_audit import audit_arms
    from .ajmc_context_locator import search_all
else:
    import ajmc_span_locator as prior
    import verify_ajmc_span_locator as independent
    from ajmc_context_audit import audit_arms
    from ajmc_context_locator import search_all

ARMS = ("baseline", "crossline", "right_only")
SIDES = ("correct", "wrong")


def nearest_controls(selected, training):
    assignments = {}
    for page in sorted(selected):
        work, number = page.rsplit("_", 1)
        choices = [
            other
            for other in training
            if other != page and other.rsplit("_", 1)[0] == work
        ]
        if choices:

            def distance(other):
                scan = int(other.rsplit("_", 1)[1])
                return abs(scan - int(number)), scan

            assignments[page] = min(choices, key=distance)
    return assignments


def checked_mentions(raw, selected):
    first = prior.documents(raw, selected)
    second = independent.indexed_documents(raw, selected)
    seen = set()
    for (page, doc, rows), (page2, doc2, other) in zip(first, second, strict=True):
        if (page, doc, rows) != (page2, doc2, other) or not rows:
            raise ValueError("Development document reconstruction differs")
        seen.add(page)
        passage, offsets = prior.render(rows)
        text, starts, ends = independent.reconstruct(other)
        if text != passage or list(zip(starts, ends, strict=True)) != offsets:
            raise ValueError("OCR passage offsets differ")
        source = prior.mentions(page, doc, rows, passage, offsets)
        check = independent.mentions(other, starts, ends)
        for entry, reference in zip(source, check, strict=True):
            fields = ("mention", "type", "source_start", "source_end", "nel_lit_ids")
            if tuple(entry[k] for k in fields) != reference:
                raise ValueError("Independent mention boundaries differ")
            yield entry, passage
    if seen != set(selected):
        raise ValueError("A reserved page is missing")


def coordinate(result):
    if result["status"] == "unique":
        (span,) = result["candidates"]
        return span["line"], span["start"], span["end"]
    return None


def provisional(row, arm):
    if row["wrong"][arm]["status"] != "unique":
        return coordinate(row["correct"][arm])
    return None


def counts(rows, arm):
    records = [{**row, **{side: row[side][arm] for side in SIDES}} for row in rows]
    return prior.tally(records)


def comparison(rows, arm):
    lost, incorrect_page_delta = 0, 0
    baseline_people = {
        provisional(row, "baseline") for row in rows if row["type"] == "pers"
    }
    leads = defaultdict(list)
    changed_occurrences = added = 0
    for row in rows:
        base = provisional(row, "baseline")
        target = provisional(row, arm)
        lost += base is not None and base != target
        incorrect_page_delta += int(row["wrong"][arm]["status"] == "unique") - int(
            row["wrong"]["baseline"]["status"] == "unique"
        )
        if base is not None or target is None:
            continue
        added += 1
        if row["observed"] == row["correct"][arm]["reading"]:
            continue
        changed_occurrences += 1
        if row["type"] == "pers" and target not in baseline_people:
            leads[(row["page"], *target)].append([row["document"], row["mention"]])
    selected = [
        dict(page=page, line=line, start=start, end=end, mentions=refs)
        for (page, line, start, end), refs in sorted(leads.items())[:8]
    ]
    return {
        "lost_baseline_provisional": lost,
        "unique_wrong_page_delta": incorrect_page_delta,
        "added_provisional": added,
        "added_differing_mentions": changed_occurrences,
        "added_differing_person_intervals": len(leads),
        "print_review": selected,
        "beyond_print_cap": len(leads) - len(selected),
    }


def evaluate(raw, lines, assignments):
    records = []
    for entry, passage in checked_mentions(raw, assignments):
        page = entry["page"]
        row = {**entry, "wrong_page": assignments[page]}
        for side, search_page in (("correct", page), ("wrong", assignments[page])):
            args = (
                passage,
                entry["source_start"],
                entry["source_end"],
                lines[search_page],
            )
            outputs = search_all(*args)
            audit_arms(*args, outputs)
            row[side] = outputs
        records.append(row)
    totals = {arm: counts(records, arm) for arm in ARMS}
    by_type = {}
    by_page = {}
    for key, groups in (("type", by_type), ("page", by_page)):
        for value in sorted({row[key] for row in records}):
            group = [row for row in records if row[key] == value]
            groups[value] = {arm: counts(group, arm) for arm in ARMS}
    return {
        "wrong_page_assignments": assignments,
        "total": totals,
        "by_page": by_page,
        "by_type": by_type,
        "comparison": {arm: comparison(records, arm) for arm in ARMS[1:]},
        "checked_mention_digests": [prior.fingerprint(row) for row in records],
    }, records


def main():
    if __package__:
        from .ajmc_context_sources import frames
    else:
        from ajmc_context_sources import frames

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-dir", type=Path, default=Path(".local-data/ajmc-source")
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--private-output", type=Path, required=True)
    args = parser.parse_args()
    destinations = (args.output, args.private_output)
    if args.output.resolve() == args.private_output.resolve() or any(
        p.exists() or not p.parent.is_dir() for p in destinations
    ):
        parser.error("Use distinct fresh output paths in existing directories")
    bindings, inputs = frames(args.data_dir)
    reports, ledgers = {}, {}
    for frame, (raw, lines, assignments) in inputs.items():
        reports[frame], ledgers[frame] = evaluate(raw, lines, assignments)
    previous = json.loads(
        Path("validation/lexinorm-ajmc-span-location.json").read_bytes()
    )
    if reports["training"]["total"]["baseline"] != previous["total"]:
        raise ValueError("Training baseline counts differ from the prior study")
    for group in ("pages", "types"):
        current = reports["training"]["by_" + group[:-1]]
        if {k: v["baseline"] for k, v in current.items()} != previous[group]:
            raise ValueError("Training baseline strata differ from the prior study")
    prior.write_json(args.private_output, ledgers)
    prior.write_json(
        args.output, {"version": 1, "bindings": bindings, "frames": reports}
    )


if __name__ == "__main__":
    main()
