"""Bind capped scan readings to the fixed context study and compute its decisions."""

import argparse
import hashlib
import json
from pathlib import Path

if __package__:
    from .ajmc_span_locator import fingerprint, write_json
else:
    from ajmc_span_locator import fingerprint, write_json

ARMS = ("crossline", "right_only")


def report_hash(raw):
    return hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()


def seal(report_raw, ledger, review):
    report = json.loads(report_raw)
    sha = report_hash(report_raw)
    if review["version"] != 1 or review["context_sha256_lf"] != sha:
        raise ValueError("Print reviews belong to a different locator result")
    expected = {}
    confirmed = {}
    for frame, result in report["frames"].items():
        entries = ledger[frame]
        if [fingerprint(r) for r in entries] != result["checked_mention_digests"]:
            raise ValueError("Source occurrence ledger differs from verification")
        confirmed[frame] = {arm: set() for arm in ARMS}
        for arm in ARMS:
            for loc in result["comparison"][arm]["print_review"]:
                key = (frame, loc["page"], loc["line"], loc["start"], loc["end"])
                expected.setdefault(key, {})[arm] = loc["mentions"]
    reviewed = set()
    for row in review["reviews"]:
        key = tuple(row[k] for k in ("frame", "page", "line", "start", "end"))
        if key in reviewed or key not in expected:
            raise ValueError("Unexpected print review")
        reviewed.add(key)
        if set(row["arms"]) != expected[key].keys() or any(
            row["mentions"] != ids for ids in expected[key].values()
        ):
            raise ValueError("Reviewed occurrence identities differ")
        status = row["status"]
        if status != "unresolved":
            exact = (row["start"], row["end"]) == (
                row["reference_start"],
                row["reference_end"],
            )
            kind = (
                (
                    "confirmed"
                    if row["observed"] != row["reference_reading"]
                    else "clean"
                )
                if exact
                else "wrong_interval"
            )
            if status != kind:
                raise ValueError("Print decision differs from its interval or reading")
        if status == "confirmed":
            for arm in row["arms"]:
                confirmed[key[0]][arm].add(key)
    if reviewed != expected.keys():
        raise ValueError("Missing capped print decisions")
    dev = report["frames"]["development"]
    cross = dev["comparison"]["crossline"]
    first, second = (confirmed["development"][arm] for arm in ARMS)
    dev_rows = ledger["development"]
    # To attribute a new true interval to the left constraint, verify that the
    # right-only arm was actually ambiguous for that same occurrence.
    disambiguated = any(
        ("development", r["page"], c["line"], c["start"], c["end"]) in first - second
        and r["correct"]["right_only"]["status"] == "ambiguous"
        for r in dev_rows
        for c in r["correct"]["crossline"]["candidates"]
    )
    wrong_rejected = sum(
        r["wrong"]["right_only"]["status"] == "unique"
        and r["wrong"]["crossline"]["status"] != "unique"
        for r in dev_rows
    )
    pending = any(
        row["status"] == "unresolved" and row["frame"] == "development"
        for row in review["reviews"]
    )
    limited = pending or any(dev["comparison"][a]["beyond_print_cap"] for a in ARMS)
    passed = (
        bool(first)
        and cross["lost_baseline_provisional"] == 0
        and cross["unique_wrong_page_delta"] <= 0
    )
    status = (
        "INDETERMINATE"
        if not dev_rows or (not passed and limited)
        else ("PASS" if passed else "FAIL")
    )
    attributed = (disambiguated or wrong_rejected > 0) and not second - first
    attribution = (
        "INDETERMINATE"
        if not dev_rows or limited
        else ("SUPPORTED" if attributed else "UNSUPPORTED")
    )
    return {
        "version": 1,
        "report_sha256_lf": sha,
        "reviews": review["reviews"],
        "confirmed": {
            f: {a: len(s) for a, s in arms.items()} for f, arms in confirmed.items()
        },
        "decisions": {"development": status, "attribution": attribution},
        "development_wrong_right_only_issuances_removed": wrong_rejected,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("report", "private", "reviews", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument(
        "--data-dir", type=Path, default=Path(".local-data/ajmc-source")
    )
    args = parser.parse_args()
    with args.reviews.open(encoding="utf-8") as stream:
        review = json.load(stream)
    # The distributed adjudications can themselves supply the replay input.
    if "context_sha256_lf" not in review:
        review["context_sha256_lf"] = review["report_sha256_lf"]
    if __package__:
        from .ajmc_context_sources import frames
    else:
        from ajmc_context_sources import frames
    raw = args.report.read_bytes()
    ledger = json.loads(args.private.read_bytes())
    bindings, inputs = frames(args.data_dir)
    if bindings != json.loads(raw)["bindings"]:
        raise ValueError("Source bindings differ")
    result = seal(raw, ledger, review)
    tree = json.loads((args.data_dir / "gt-tree.json").read_bytes())
    images = {
        row["path"]: row["sha"] for row in tree["tree"] if row["path"].endswith(".png")
    }
    for row in result["reviews"]:
        if row["status"] == "unresolved":
            continue
        frame, page, name = row["frame"], row["page"], row["line"]
        text = inputs[frame][1][page][name]
        work = page.rsplit("_", 1)[0]
        if (
            images[f"data/{work}/GT-pairs/{name}.png"] != row["png_git_blob"]
            or text[row["reference_start"] : row["reference_end"]]
            != row["reference_reading"]
            or text[row["start"] : row["end"]] != row["reading"]
        ):
            raise ValueError("Reviewed image or transcription does not match source")
        for doc, mention in row["mentions"]:
            (match,) = (
                r
                for r in ledger[frame]
                if (r["page"], r["document"], r["mention"]) == (page, doc, mention)
            )
            if match["observed"] != row["observed"]:
                raise ValueError("Observed mention differs from registered source")
    write_json(args.output, result)


if __name__ == "__main__":
    main()
