"""Acquire canonical EPUB passages and score the frozen three-input challenge."""

import argparse
import hashlib
import json
import re
import string
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

from lexinorm_clean_risk import (
    DEFAULT_ALPHA,
    finite_risk_pvalue,
    finite_risk_upper_count,
    finite_zero_hit_minimum,
)

EPUB = "{http://www.idpf.org/2007/ops}type"
OPF = "{http://www.idpf.org/2007/opf}"
LANG = "{http://purl.org/dc/elements/1.1/}language"
XHTML = "{http://www.w3.org/1999/xhtml}"
PACKAGE = "src/epub/content.opf"
LETTERS = frozenset(string.ascii_letters)
ARMS = ("clean", "split", "merge")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def offsets(text, direction):
    space = int(direction == "split")
    return [
        i
        for i in range(1, len(text) - space)
        if text[i - 1] in LETTERS
        and text[i + space] in LETTERS
        and (not space or text[i] == " ")
    ]


def find_paragraph(raw):
    root = ET.fromstring(raw)
    if root.tag != XHTML + "html":
        raise ValueError("unexpected_xhtml_root")
    for body in root.iter():
        if "bodymatter" not in body.get(EPUB, "").split():
            continue
        for paragraph in body.iter(XHTML + "p"):
            if any(
                node.tag
                in {XHTML + "br", XHTML + "img", "{http://www.w3.org/2000/svg}svg"}
                or "noteref" in node.get(EPUB, "").split()
                for node in paragraph.iter()
            ):
                continue
            text = " ".join("".join(paragraph.itertext()).split())
            if (
                80 <= len(text) <= 800
                and len(re.findall("[A-Za-z]+", text)) >= 12
                and all(offsets(text, direction) for direction in ("split", "merge"))
            ):
                return text, list(root.iter(XHTML + "p")).index(paragraph)
    return None


def passage(read):
    package = ET.fromstring(read(PACKAGE))
    language = package.findtext(f"{OPF}metadata/{LANG}", "").strip().lower()
    if language.split("-")[0] != "en":
        raise ValueError("language_outside_scope")
    items = {
        item.attrib["id"]: item for item in package.findall(f"{OPF}manifest/{OPF}item")
    }
    scanned = 0
    for ref in package.findall(f"{OPF}spine/{OPF}itemref"):
        if ref.get("linear", "yes") == "no":
            continue
        item = items[ref.attrib["idref"]]
        if item.get("media-type") != "application/xhtml+xml":
            continue
        href = item.attrib["href"]
        if (
            not re.fullmatch(r"[A-Za-z0-9_.\-/]+", href)
            or href.startswith("/")
            or ".." in PurePosixPath(href).parts
        ):
            raise ValueError("unsupported_spine_path")
        path = f"src/epub/{href}"
        found = find_paragraph(read(path))
        if found is not None:
            text, ordinal = found
            return text, path, ordinal
        scanned += 1
        if scanned == 40:
            break
    raise ValueError("no_eligible_paragraph")


def work_inputs(work, clean):
    rows = {}
    for direction in ("split", "merge"):
        offset = min(
            offsets(clean, direction),
            key=lambda i: (digest(f"{work}|{direction}|{i}".encode()), i),
        )
        if direction == "split":
            observed = clean[:offset] + clean[offset + 1 :]
        else:
            observed = clean[:offset] + " " + clean[offset:]
        rows[direction] = (observed, offset)
    rows["clean"] = (clean, None)
    return rows


def acquire_work(work, pin, cache, *, attempts=1):
    if not re.fullmatch(r"[a-zA-Z0-9_.-]+", work) or work in {".", ".."}:
        raise ValueError("Invalid repository identifier")
    if not re.fullmatch(r"[0-9a-f]{40}", pin):
        raise ValueError("Invalid revision")
    if attempts < 1:
        raise ValueError("Expected at least one acquisition attempt")
    raw_hashes = {}
    retried = {}

    def read(path):
        dest = cache / work / pin / path
        if not dest.exists():
            url = f"https://raw.githubusercontent.com/standardebooks/{work}/{pin}/{quote(path)}"
            req = Request(url, headers={"User-Agent": "LexiNorm-research"})
            for attempt in range(attempts):
                try:
                    with urlopen(req, timeout=20) as response:
                        raw = response.read()
                except (URLError, TimeoutError) as error:
                    recoverable = not isinstance(error, HTTPError) or (
                        error.code == 429 or 500 <= error.code < 600
                    )
                    if not recoverable or attempt + 1 == attempts:
                        raise
                    retried[path] = attempt + 1
                else:
                    break
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(raw)
        raw = dest.read_bytes()
        raw_hashes[path] = digest(raw)
        return raw

    record = {"work": work, "commit": pin, "objects": raw_hashes}
    if attempts > 1:
        record["transport_retries"] = retried
    try:
        text, path, ordinal = passage(read)
    except (OSError, ValueError, KeyError, ET.ParseError) as exc:
        record["missing"] = (
            str(exc) if isinstance(exc, ValueError) else type(exc).__name__
        )
        return record, {}
    record.update(path=path, paragraph_index=ordinal, text_sha256=digest(text.encode()))
    return record, work_inputs(work, text)


def write_json(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as target:
        json.dump(value, target, indent=2, sort_keys=True, ensure_ascii=False)
        target.write("\n")


def prepare(pins, directory, cache, *, attempts=1):
    directory.mkdir(parents=True, exist_ok=False)
    with ThreadPoolExecutor(4) as workers:
        results = list(
            workers.map(lambda row: acquire_work(*row, cache, attempts=attempts), pins)
        )
    blind, references, locators = [], [], []
    for record, inputs in results:
        locators.append(record)
        for arm, (observed, offset) in inputs.items():
            row_id = digest(f"v1/{record['work']}/{arm}".encode())
            blind.append({"id": row_id, "text": observed})
            references.append(
                {"id": row_id, "work": record["work"], "arm": arm, "target": offset}
            )
    with (directory / "input.jsonl").open("x", encoding="utf-8", newline="\n") as dest:
        for row in sorted(blind, key=lambda item: item["id"]):
            dest.write(json.dumps(row, ensure_ascii=False) + "\n")
    write_json(directory / "locators.json", locators)
    write_json(directory / "keys.json", references)


def assess(observed, reference, arm, target, edits):
    changes = dict(edits)
    if len(changes) != len(edits):
        raise ValueError("Repeated coordinate")
    edited = observed
    for i, present in sorted(changes.items(), reverse=True):
        if (
            type(present) is not bool
            or type(i) is not int
            or i not in offsets(observed, "split" if present else "merge")
        ):
            raise ValueError("Invalid edit for original input")
        edited = edited[:i] + (edited[i + 1 :] if present else " " + edited[i:])
    if arm == "clean":
        if target is not None or observed != reference:
            raise ValueError("Invalid clean reference")
        required = False
    else:
        expected = reference[:target] + (
            reference[target + 1 :] if arm == "split" else " " + reference[target:]
        )
        if observed != expected or target not in offsets(reference, arm):
            raise ValueError("Invalid planted reference")
        required = changes.get(target) is (arm == "merge")
    return Counter(
        works=1,
        edits=len(edits),
        works_altered=int(edited != observed),
        exact=int(edited == reference),
        target_selected=int(required),
        target_with_collateral=int(required and edited != reference),
        missed_target=int(arm != "clean" and not required),
        off_target_edits=len(edits) - int(required),
    )


def frame_pins(frame):
    rows = frame["sampling"]["selected_repositories"]
    pins = [
        (r["full_name"].removeprefix("standardebooks/"), r["head_commit"]) for r in rows
    ]
    if len(set(work for work, _ in pins)) != 24 or len(pins) != 24:
        raise ValueError("Sample identity mismatch")
    return pins


def unique_index(rows):
    indexed = {row["id"]: row for row in rows}
    if len(indexed) != len(rows):
        raise ValueError("Repeated row identifier")
    return indexed


def score_pins(pins, directory):
    def load(name):
        return json.loads((directory / name).read_bytes())

    locators = load("locators.json")
    if [(r["work"], r["commit"]) for r in locators] != pins:
        raise ValueError("Source identities differ")
    lines = (directory / "input.jsonl").read_bytes()
    inputs = unique_index([json.loads(line) for line in lines.splitlines()])
    keys = unique_index(load("keys.json"))
    selected = load("prediction.json")
    policy_report = load("issuance.json")
    if any(r["input_sha256"] != digest(lines) for r in (selected, policy_report)):
        raise ValueError("Predictions bound to different inputs")
    pred = unique_index(selected["rows"])
    issuance = unique_index(policy_report["rows"])
    if not (inputs.keys() == keys.keys() == pred.keys() == issuance.keys()):
        raise ValueError("Missing or additional predictions")
    groups = {arm: Counter() for arm in ARMS}
    eligible = set()
    per_work = {}
    for record in locators:
        if "missing" in record:
            continue
        work = record["work"]
        ids = {arm: digest(f"v1/{work}/{arm}".encode()) for arm in ARMS}
        clean = inputs[ids["clean"]]["text"]
        if digest(clean.encode()) != record["text_sha256"]:
            raise ValueError("Passage digest differs")
        for arm, (observed, target) in work_inputs(work, clean).items():
            key = ids[arm]
            if (
                keys[key] != {"id": key, "target": target, "work": work, "arm": arm}
                or inputs[key]["text"] != observed
            ):
                raise ValueError("Perturbation identity differs")
            counts = assess(observed, clean, arm, target, pred[key]["edits"])
            count = len(pred[key]["edits"])
            if issuance[key]["edits"] != count or issuance[key]["changed"] != bool(
                count
            ):
                raise ValueError("Public issuance disagrees with edit coordinates")
            gaps = issuance[key]["eligible_gaps"]
            if type(gaps) is not int or not count <= gaps <= len(observed):
                raise ValueError("Invalid eligible gap count")
            counts["eligible_gaps"] = gaps
            groups[arm].update(counts)
            per_work.setdefault(work, {})[arm] = counts
            eligible.add(key)
    if eligible != set(pred):
        raise ValueError("Unexpected observations for missing work")
    witnesses = {
        "input_sha256": digest(lines),
        "private_predictions_sha256": digest(
            (directory / "prediction.json").read_bytes()
        ),
    }
    return groups, locators, witnesses, per_work


def summarize(frame, directory):
    pins = frame_pins(frame)
    return summarize_sample(
        frame["population"]["eligible_count"], len(pins), score_pins(pins, directory)
    )


def summarize_sample(N, n, scored):
    groups, locators, witnesses, _ = scored
    missing = n - groups["clean"]["works"]
    hits = groups["clean"]["works_altered"]
    worst = hits + missing
    pvalue = finite_risk_pvalue(N, n, worst)
    return {
        "version": 1,
        "policy": "RFC endorsement at natural issuance",
        "population": N,
        "sample": n,
        "missing": missing,
        **witnesses,
        "groups": groups,
        "copy_comparator_exact": {
            arm: groups[arm]["works"] if arm == "clean" else 0 for arm in ARMS
        },
        "works_with_source_locator": locators,
        "both_planted_directions_repaired": all(
            groups[arm]["exact"] > 0 for arm in ("split", "merge")
        ),
        "finite_frame": {
            "sample_harm_interval": [hits, worst],
            "upper_population_harmed_count": finite_risk_upper_count(N, n, worst),
            "upper_at_zero_observed_and_missing": finite_risk_upper_count(N, n, 0),
            "minimum_zero_hit_sample_at_1_per_500": finite_zero_hit_minimum(N),
            "worst_case_pvalue_fraction": str(pvalue),
            "supports_at_most_1_per_500": pvalue <= DEFAULT_ALPHA,
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    fetch = commands.add_parser("prepare")
    fetch.add_argument("--cache", type=Path, required=True)
    score = commands.add_parser("summarize")
    score.add_argument("--output", type=Path, required=True)
    for command in (fetch, score):
        command.add_argument("--frame", type=Path, required=True)
        command.add_argument("--directory", type=Path, required=True)
    args = parser.parse_args()
    frame = json.loads(args.frame.read_bytes())
    if args.command == "prepare":
        prepare(frame_pins(frame), args.directory, args.cache)
    else:
        result = summarize(frame, args.directory)
        result["frame_sha256_lf"] = digest(
            args.frame.read_bytes().replace(b"\r\n", b"\n")
        )
        write_json(args.output, result)


if __name__ == "__main__":
    main()
