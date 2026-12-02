"""Replay the registered sample and census its fixed-revision complement."""

import argparse
import json
import re
from collections import Counter
from fractions import Fraction
from pathlib import Path

from clean_passage_challenge import (
    ARMS,
    PACKAGE,
    digest,
    frame_pins,
    passage,
    prepare,
    score_pins,
    summarize_sample,
    write_json,
)

FRAME_SHA = "558ccd96ad67b2c2fb09d16297682898efe911635e8f52ddd07c9165945d6732"
SAMPLE_SHA = "7bbace0821bb66812d216f77e094a37e15457a60ce8955018fbcbe26045358a9"
SAMPLE_ISSUANCE_SHA = "35493093b6a540a5de929a9f5d14b0b20f2e8f8705c37dbd607fb334757f894f"
INDEX_SHA = "701ae6afa7c1c577fc4cdf30e6015225b7d7ee2809ee43f6ad6f6989518e2efe"
TRAINING_SHA = "db389a911b011aa82fb194352965226a14548310c1a028f6041b1619c7f2dc65"
STRUCTURAL = {
    "language_outside_scope",
    "no_eligible_paragraph",
    "unsupported_spine_path",
}


def lf_bytes(path):
    return path.read_bytes().replace(b"\r\n", b"\n")


def checked_json(path, expected):
    raw = lf_bytes(path)
    if digest(raw) != expected:
        raise ValueError(f"Frozen digest differs for {path.name}")
    return json.loads(raw)


def partition(frame):
    sample = frame_pins(frame)
    manifest = frame["repository_revision_manifest"]
    states = manifest["states"]
    by_name = {}
    repository_ids = set()
    revisions = set()
    for state in states:
        name = state["full_name"]
        pin = state["head_commit_observed_at_manifest_query"]
        identifier = state["id"]
        if (
            not re.fullmatch(r"standardebooks/[a-zA-Z0-9_.-]+", name)
            or name in {"standardebooks/.", "standardebooks/.."}
            or not re.fullmatch(r"[0-9a-f]{40}", pin)
            or type(identifier) is not int
            or identifier <= 0
            or identifier in repository_ids
            or name in by_name
            or pin in revisions
        ):
            raise ValueError("Invalid catalogue identity or revision")
        repository_ids.add(identifier)
        revisions.add(pin)
        by_name[name] = (identifier, pin)
    if (
        not len(states)
        == manifest["unit_count"]
        == frame["population"]["eligible_count"]
        == 99
    ):
        raise ValueError("Incomplete catalogue")
    for row in frame["sampling"]["selected_repositories"]:
        if by_name.get(row["full_name"]) != (row["id"], row["head_commit"]):
            raise ValueError("Previous sample pin or repository identifier differs")
    sample_names = {name for name, _ in sample}
    complement = [
        (name.removeprefix("standardebooks/"), pin)
        for name, (_, pin) in by_name.items()
        if name.removeprefix("standardebooks/") not in sample_names
    ]
    if len(complement) != 75:
        raise ValueError("Incomplete or overlapping catalogue split")
    return sample, complement


def check_issuance(directory, *, original):
    raw = lf_bytes(directory / "issuance.json")
    if original and digest(raw) != SAMPLE_ISSUANCE_SHA:
        raise ValueError("Previous issuance digest differs")
    data = json.loads(raw)
    if (
        data["version"] != 1
        or data["rfc_index_sha256"] != INDEX_SHA
        or data["training_corpus_sha256"] != TRAINING_SHA
    ):
        raise ValueError("Frozen policy resources differ")
    rows = data["rows"]
    totals = {
        "rows": len(rows),
        "changed_rows": sum(row["changed"] for row in rows),
        "eligible_gaps": sum(row["eligible_gaps"] for row in rows),
        "edits": sum(row["edits"] for row in rows),
    }
    if (
        any(
            type(row["changed"]) is not bool or type(row["edits"]) is not int
            for row in rows
        )
        or data["totals"] != totals
    ):
        raise ValueError("Issuance counts differ")
    return digest(raw)


def verify_locator(locator, cache):
    objects = locator["objects"]
    hashes = {}
    directory = cache / locator["work"] / locator["commit"]

    def read(name):
        raw = (directory / name).read_bytes()
        hashes[name] = digest(raw)
        return raw

    for name, expected in objects.items():
        if (
            not re.fullmatch(r"src/epub/[a-zA-Z0-9_./-]+", name)
            or ".." in Path(name).parts
        ):
            raise ValueError("Invalid cache path")
        if digest((directory / name).read_bytes()) != expected:
            raise ValueError("Cached source digest differs")
    missing = locator.get("missing")
    if missing in STRUCTURAL:
        try:
            passage(read)
        except ValueError as error:
            if str(error) == missing and hashes == objects:
                return "structural"
            raise
        raise ValueError("Structural missingness did not replay")
    if missing:
        return "unverified"
    if PACKAGE not in objects:
        raise ValueError("Package is absent from passage witness")
    text, path, index = passage(read)
    if (hashes, path, index, digest(text.encode())) != (
        objects,
        locator["path"],
        locator["paragraph_index"],
        locator["text_sha256"],
    ):
        raise ValueError("Passage locator did not replay")
    return None


def compact_record(locator, scores, partition_name, missingness):
    result = dict(locator, partition=partition_name)
    if missingness is not None:
        result["missingness"] = missingness
    else:
        payload = json.dumps(scores, sort_keys=True, separators=(",", ":")).encode()
        result["outcome_sha256"] = digest(payload)
    return result


def cohort(groups, size, rows):
    missing = Counter(row["missingness"] for row in rows if "missingness" in row)
    clean = groups["clean"]
    observed = clean["works"]
    absent = size - observed
    if (
        absent != sum(missing.values())
        or observed != clean["exact"] + clean["works_altered"]
    ):
        raise ValueError("Invalid complete-work count")
    return {
        "works": size,
        "observed": observed,
        "missing": absent,
        "missing_by_kind": dict(sorted(missing.items())),
        "groups": groups,
        "copy_comparator_exact": {
            arm: observed if arm == "clean" else 0 for arm in ARMS
        },
        "clean_altered": clean["works_altered"],
        "clean_preserved": clean["exact"],
        "clean_preserved_fraction": [clean["exact"], observed] if observed else None,
        "both_planted_directions_repaired": all(
            groups[arm]["exact"] > 0 for arm in ("split", "merge")
        ),
    }


def census(frame, sample_result, sample_directory, complement_directory, cache):
    sample, complement = partition(frame)
    cohorts = {}
    totals = {arm: Counter() for arm in ARMS}
    witness = {}
    catalogue = []
    parts = (
        ("original", sample, sample_directory),
        ("complement", complement, complement_directory),
    )
    for name, pins, directory in parts:
        issuance_sha = check_issuance(directory, original=name == "original")
        scored = score_pins(pins, directory)
        groups, locators, witnesses, per_work = scored
        if name == "original":
            previous = summarize_sample(99, 24, scored)
            if dict(previous, frame_sha256_lf=FRAME_SHA) != sample_result:
                raise ValueError("Previous sampled results did not replay")
        rows = []
        for locator in locators:
            absence = verify_locator(locator, cache)
            rows.append(
                compact_record(locator, per_work.get(locator["work"]), name, absence)
            )
        cohorts[name] = cohort(groups, len(pins), rows)
        witness[name] = dict(witnesses, issuance_sha256_lf=issuance_sha)
        for arm in ARMS:
            totals[arm].update(groups[arm])
        catalogue.extend(rows)
    complete = cohort(totals, len(catalogue), catalogue)
    cohorts["all"] = complete
    harms, missing, population = (
        complete["clean_altered"],
        complete["missing"],
        complete["works"],
    )
    return {
        "version": 1,
        "scope": "Fixed revisions in the 99-work Standard Ebooks catalogue stratum",
        "policy": "RFC endorsement at natural issuance",
        "frame_sha256_lf": FRAME_SHA,
        "original_sample_result_sha256_lf": SAMPLE_SHA,
        "replay_digests": witness,
        "cohorts": cohorts,
        "clean_alteration_fraction_range": {
            "numerator": [harms, harms + missing],
            "denominator": population,
            "lower_exceeds_1_per_500": Fraction(harms, population) > Fraction(1, 500),
            "supports_at_most_1_per_500": Fraction(harms + missing, population)
            <= Fraction(1, 500),
        },
        "works_with_source_locator": catalogue,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    fetch = actions.add_parser("prepare")
    score = actions.add_parser("summarize")
    for action in (fetch, score):
        for name in ("frame", "directory", "cache"):
            action.add_argument("--" + name, type=Path, required=True)
    for name in ("sample-directory", "sample-result", "output"):
        score.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    try:
        frame = checked_json(args.frame, FRAME_SHA)
        if args.action == "prepare":
            _, pins = partition(frame)
            prepare(pins, args.directory, args.cache, attempts=2)
        else:
            sample = checked_json(args.sample_result, SAMPLE_SHA)
            write_json(
                args.output,
                census(
                    frame, sample, args.sample_directory, args.directory, args.cache
                ),
            )
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(2, f"Passage census failed: {error}\n")


if __name__ == "__main__":
    main()
