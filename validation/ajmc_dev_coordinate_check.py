"""Score masked AjMC development locations against independently marked print spans."""

import argparse
import hashlib
import json
from pathlib import Path

if __package__:
    from . import ajmc_span_locator as prior
    from . import ajmc_train_pages as inventory
    from .ajmc_context_sources import frames
    from .ajmc_context_study import ARMS, checked_mentions, counts, provisional
else:
    import ajmc_span_locator as prior
    import ajmc_train_pages as inventory
    from ajmc_context_sources import frames
    from ajmc_context_study import ARMS, checked_mentions, counts, provisional

REFERENCE_LIMIT = 32
STRATA = ("equal", "different", "unresolved")
OUTCOMES = (
    "exact_coordinate",
    "wrong_coordinate",
    "abstained",
    "disqualified_wrong_page",
    "unverified_coordinate",
)


def digest_lf(raw):
    return hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()


def occurrence_key(row):
    return row["page"], row["document"], row["mention"]


def reference_coordinate(row, lines, images):
    if row["status"] == "unresolved":
        return None
    if row["status"] not in STRATA:
        raise ValueError("Unknown reference adjudication")
    line, start, end = (row[k] for k in ("line", "start", "end"))
    if (
        not isinstance(line, str)
        or line not in lines
        or type(start) is not int
        or type(end) is not int
        or not 0 <= start < end <= len(lines[line])
        or row["png_git_blob"] != images[line]
        or row["reading"] != lines[line][start:end]
        or (row["observed"] != row["reading"]) != (row["status"] == "different")
    ):
        raise ValueError("Reference interval does not match the pinned line and image")
    return line, start, end


def verify_frame(frame, ledger, source_entries, assignments):
    if frame["wrong_page_assignments"] != assignments:
        raise ValueError("Development control assignments differ from the source")
    if frame["checked_mention_digests"] != [prior.fingerprint(row) for row in ledger]:
        raise ValueError("Development ledger differs from checked mention digests")
    if frame["total"] != {arm: counts(ledger, arm) for arm in ARMS}:
        raise ValueError("Development aggregate counts differ from the ledger")
    for original, row in zip(source_entries, ledger, strict=True):
        if (
            any(row[key] != value for key, value in original.items())
            or row["wrong_page"] != assignments[row["page"]]
        ):
            raise ValueError("Development ledger differs from independently parsed OCR")


def classify(row, arm, reference):
    offered = provisional(row, arm)
    if offered is not None:
        if reference is None:
            return "unverified_coordinate"
        return "exact_coordinate" if offered == reference else "wrong_coordinate"
    if (
        row["correct"][arm]["status"] == "unique"
        and row["wrong"][arm]["status"] == "unique"
    ):
        return "disqualified_wrong_page"
    return "abstained"


def score(report_raw, ledger, reference_raw, source_bindings, development, images):
    report = json.loads(report_raw)
    reference = json.loads(reference_raw)
    development_raw, page_lines, assignments = development
    page = reference["page"]
    if (
        type(report["version"]) is not int
        or report["version"] != 1
        or type(reference["version"]) is not int
        or reference["version"] != 1
        or report["bindings"] != source_bindings
        or reference["development_blob"] != source_bindings["development_blob"]
        or reference["ocr_commit"]
        != source_bindings["development_disjoint_page_inventory"]["ocr_commit"]
        or page not in assignments
    ):
        raise ValueError(
            "Report and reference do not bind to the pinned development frame"
        )
    source_entries = [
        entry for entry, _ in checked_mentions(development_raw, assignments)
    ]
    verify_frame(report["frames"]["development"], ledger, source_entries, assignments)
    people = [row for row in ledger if row["page"] == page and row["type"] == "pers"]
    selected = people[:REFERENCE_LIMIT]
    if (
        type(reference["total_annotated_people"]) is not int
        or reference["total_annotated_people"] != len(people)
        or len(reference["rows"]) != len(selected)
    ):
        raise ValueError(
            "Reference does not cover the first registered person mentions"
        )
    by_arm = {arm: {key: dict.fromkeys(OUTCOMES, 0) for key in STRATA} for arm in ARMS}
    denominators = dict.fromkeys(STRATA, 0)
    summaries = []
    for row, truth in zip(selected, reference["rows"], strict=True):
        _, document, mention = occurrence_key(row)
        if (
            type(truth["document"]) is not int
            or type(truth["mention"]) is not int
            or (document, mention, row["observed"])
            != (truth["document"], truth["mention"], truth["observed"])
        ):
            raise ValueError("Reference row differs from the ordered person census")
        target = reference_coordinate(truth, page_lines[page], images)
        stratum = truth["status"]
        outcomes = {arm: classify(row, arm, target) for arm in ARMS}
        for arm, outcome in outcomes.items():
            by_arm[arm][stratum][outcome] += 1
        denominators[stratum] += 1
        summaries.append(
            dict(
                document=document,
                mention=mention,
                reference_status=stratum,
                arms=outcomes,
            )
        )
    different = denominators["different"]
    return {
        "version": 1,
        "bindings": {
            "report_sha256_lf": digest_lf(report_raw),
            "reference_sha256_lf": digest_lf(reference_raw),
        },
        "page": page,
        "total_annotated_people": len(people),
        "sampled_people": len(selected),
        "denominators": denominators,
        "by_arm": by_arm,
        "exact_among_different": {
            arm: (
                by_arm[arm]["different"]["exact_coordinate"] / different
                if different
                else None
            )
            for arm in ARMS
        },
        "rows": summaries,
    }


def png_blobs(tree, page):
    result = {}
    for item in tree["tree"]:
        match = inventory.LINE.fullmatch(item["path"])
        if not match or match["side"] != "png":
            continue
        work, scan, number, _ = match.groups()
        if page == f"{work}_{scan}":
            result[f"{page}_{number}"] = item["sha"]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("report", "private", "reference", "output"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument(
        "--data-dir", type=Path, default=Path(".local-data/ajmc-source")
    )
    args = parser.parse_args()
    try:
        if args.output.exists():
            raise ValueError("Use a fresh output path")
        bindings, inputs = frames(args.data_dir)
        reference_raw = args.reference.read_bytes()
        page = json.loads(reference_raw)["page"]
        tree = json.loads((args.data_dir / "gt-tree.json").read_bytes())
        result = score(
            args.report.read_bytes(),
            json.loads(args.private.read_bytes())["development"],
            reference_raw,
            bindings,
            inputs["development"],
            png_blobs(tree, page),
        )
        prior.write_json(args.output, result)
    except (KeyError, OSError, TypeError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
