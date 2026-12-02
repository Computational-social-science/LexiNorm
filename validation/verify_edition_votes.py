"""Independently reconstruct the scoped edition vote diagnosis."""

import argparse
import json
import re
from collections import Counter
from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree as ET

from lexinorm_clean_work_probe import frozen_resources

P = "{http://www.w3.org/1999/xhtml}"
EPUB_TYPE = "{http://www.idpf.org/2007/ops}type"
EXCLUDED = {P + "img", P + "br", "{http://www.w3.org/2000/svg}svg"}
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
WORDS = re.compile(r"[A-Za-z]+")
KINDS = ("clean", "split", "merge")
POLICIES = ("rfc", "combined", "shuffled")


def insist(condition, message):
    if not condition:
        raise ValueError(message)


def digest(raw):
    return sha256(raw).hexdigest()


def normalized(path):
    return path.read_bytes().replace(b"\r\n", b"\n")


def letter_stream(text):
    return "".join(WORDS.findall(text)).lower()


def contexts(raw, ordinal):
    root = ET.fromstring(raw)
    paragraphs = list(root.iter(P + "p"))
    original = " ".join("".join(paragraphs[ordinal].itertext()).split())
    body = {
        paragraph
        for node in root.iter()
        if "bodymatter" in node.get(EPUB_TYPE, "").split()
        for paragraph in node.iter(P + "p")
    }
    insist(paragraphs[ordinal] in body and original, "Invalid source target")
    valid = {}
    for position, paragraph in enumerate(paragraphs):
        if (
            position != ordinal
            and paragraph in body
            and not any(
                node.tag in EXCLUDED or "noteref" in node.get(EPUB_TYPE, "").split()
                for node in paragraph.iter()
            )
        ):
            text = " ".join("".join(paragraph.itertext()).split())
            if text and letter_stream(original) not in letter_stream(text):
                valid.setdefault(text.casefold(), text)
    return original, valid


def context_hash(paragraphs):
    return digest(
        json.dumps(
            sorted(paragraphs), ensure_ascii=False, separators=(",", ":")
        ).encode()
    )


def classify(desired, rival):
    if desired > rival:
        return "desired_supported" if desired >= 2 else "desired_weak"
    if rival > desired:
        return "rival_supported" if rival >= 2 else "rival_weak"
    return "tied_positive" if desired else "zero_both"


def word_pieces(text, offset, present):
    left = offset
    right = offset + int(present)
    insist(
        0 < left <= right < len(text)
        and text[left - 1] in LETTERS
        and text[right] in LETTERS
        and text[left:right] == (" " if present else ""),
        "Invalid focal coordinate",
    )
    while left > 0 and text[left - 1] in LETTERS:
        left -= 1
    while right < len(text) and text[right] in LETTERS:
        right += 1
    return text[left:offset].lower(), text[offset + int(present) : right].lower()


def directed_pair(text, gap, correct_space, paragraphs):
    left, right = word_pieces(text, *gap)
    flags = re.IGNORECASE | re.ASCII
    closed = re.compile(rf"(?<![A-Za-z]){left}{right}(?![A-Za-z])", flags)
    opened = re.compile(rf"(?<![A-Za-z]){left} {right}(?![A-Za-z])", flags)
    counts = (
        sum(bool(opened.search(paragraph)) for paragraph in paragraphs.values()),
        sum(bool(closed.search(paragraph)) for paragraph in paragraphs.values()),
    )
    return counts if correct_space else counts[::-1]


def render(text, edits):
    occupied = set()
    for offset, present in edits:
        insist(
            type(offset) is int and type(present) is bool and offset not in occupied,
            "Repeated or invalid decision coordinate",
        )
        word_pieces(text, offset, present)
        occupied.add(offset)
    for offset, present in sorted(edits, reverse=True):
        suffix = text[offset + int(present) :]
        text = text[:offset] + (suffix if present else " " + suffix)
    return text


def groups_for(kind, exact, works):
    if kind == "clean":
        return {"altered_by_both": works - exact["rfc"] - exact["combined"]}
    old_only = (exact["local"] | exact["allocation"]) - exact["rfc"]
    combined_only = exact["combined"] - exact["rfc"]
    return {
        "missed_control_only_repairs": old_only - combined_only,
        "added_combined_repairs": combined_only,
    }


def summarize(kind, rows):
    actions = {
        arm: Counter(
            focal_edit_selected=0,
            other_edits=0,
            focal_with_other_edits=0,
            focal_left_unchanged=0,
        )
        for arm in POLICIES
    }
    hist = {name: Counter() for name in ("same_work", "shuffled")}
    focal = high = 0
    for text, target, choices, eligible, context in rows:
        gaps = (
            choices["rfc"] | choices["combined"]
            if kind == "clean"
            else {(target, kind == "merge")}
        )
        focal += len(gaps)
        high += len(gaps & eligible)
        for gap in gaps:
            correct = gap[1] if kind == "clean" else not gap[1]
            for name, paragraphs in context.items():
                hist[name][directed_pair(text, gap, correct, paragraphs)] += 1
            for arm, counts in actions.items():
                selection = choices[arm]
                selected = gap in selection
                other = len(selection - {gap})
                counts["focal_edit_selected"] += selected
                counts["focal_left_unchanged"] += not selected
                counts["other_edits"] += other
                counts["focal_with_other_edits"] += selected and bool(other)
    votes = {}
    for name, pairs in hist.items():
        categories = Counter()
        for (desired, rival), total in pairs.items():
            categories[classify(desired, rival)] += total
        votes[name] = {
            "categories": categories,
            "histogram": [
                {"desired": desired, "rival": rival, "positions": total}
                for (desired, rival), total in sorted(pairs.items())
            ],
        }
    return {
        "inputs": len(rows),
        "focal_positions": focal,
        "focal_positions_in_high_confidence_pool": high,
        "policy_actions": actions,
        "paragraph_votes": votes,
    }


def indexed(rows):
    rows = list(rows)
    output = {row["id"]: row for row in rows}
    insist(len(output) == len(rows), "Duplicate frozen row")
    return output


def load_inputs(args, census):
    by_partition = {}
    for name, path in (
        ("original", args.sample_directory),
        ("complement", args.complement_directory),
    ):
        inputs = (path / "input.jsonl").read_bytes()
        previous = (path / "prediction.json").read_bytes()
        bindings = census["replay_digests"][name]
        insist(
            digest(inputs) == bindings["input_sha256"]
            and digest(previous) == bindings["private_predictions_sha256"],
            "Baseline input or decisions changed",
        )
        by_partition[name] = (
            indexed(json.loads(line) for line in inputs.splitlines()),
            indexed(json.loads(previous)["rows"]),
            indexed(json.loads((path / "keys.json").read_bytes())),
        )
    return by_partition


def replay(args, census, witness, audit):
    original_rows = load_inputs(args, census)
    model, protected, _, index_hash = frozen_resources(args)
    insist(index_hash == witness["bindings"]["rfc_index_sha256"], "RFC index differs")
    source = {}
    for row in census["works_with_source_locator"]:
        if "missing" not in row:
            raw = (args.cache / row["work"] / row["commit"] / row["path"]).read_bytes()
            insist(digest(raw) == row["objects"][row["path"]], "Source digest differs")
            original, own = contexts(raw, row["paragraph_index"])
            insist(
                digest(original.encode()) == row["text_sha256"], "Source text differs"
            )
            source[row["work"]] = original, own, row["partition"]
    works = sorted(source)
    insist(len(works) == audit["verified_works"], "Observed scope differs")
    results = {}
    for kind in KINDS:
        inputs, exact, totals = {}, {}, {}
        roster = {entry["work"]: entry for entry in witness["conditions"][kind]}
        insist(
            roster.keys() == source.keys()
            and len(witness["conditions"][kind]) == len(works),
            "Observed roster differs",
        )
        for work, donor in zip(works, works[1:] + works[:1], strict=True):
            clean, own, subset = source[work]
            other = {
                key: para
                for key, para in source[donor][1].items()
                if letter_stream(clean) not in letter_stream(para)
            }
            entry = roster[work]
            row_id = digest(f"v1/{work}/{kind}".encode())
            observed, prior, keys = original_rows[subset]
            text = observed[row_id]["text"]
            key = keys[row_id]
            target = key["target"]
            insist(
                key["work"] == work
                and key["arm"] == kind
                and (target is None) == (kind == "clean")
                and render(
                    text, set() if kind == "clean" else {(target, kind == "merge")}
                )
                == clean
                and entry["id"] == row_id
                and digest(text.encode()) == entry["source_sha256"]
                and entry["shuffled_work"] == donor
                and context_hash(own) == entry["context_sha256"]
                and context_hash(other) == entry["shuffled_context_sha256"]
                and sorted(entry["choices"]["rfc"]) == sorted(prior[row_id]["edits"]),
                "Reference, context or blind witness differs",
            )
            choices = {}
            for arm, saved in entry["choices"].items():
                edits = list(map(tuple, saved))
                choices[arm] = set(edits)
                if render(text, edits) == clean:
                    exact.setdefault(arm, set()).add(work)
                altered = bool(edits)
                total = totals.setdefault(arm, Counter())
                total["edits"] += len(edits)
                total["works_altered"] += altered
            inputs[work] = (
                text,
                target,
                choices,
                {"same_work": own, "shuffled": other},
            )
        for arm, total in totals.items():
            expected = audit["totals"][kind][arm]
            insist(
                len(exact.setdefault(arm, set())) == expected["exact"]
                and all(expected[key] == value for key, value in total.items()),
                "Independent exactness or issuance differs",
            )
        results[kind] = {}
        for label, members in groups_for(kind, exact, set(works)).items():
            rows = []
            for work in sorted(members):
                text, target, choices, evidence = inputs[work]
                eligible = {
                    (gap.offset, gap.present)
                    for gap in model.rank(text, protected(text))
                    if gap.high_confidence
                }
                insist(
                    all(choices[arm] <= eligible for arm in POLICIES),
                    "Edit outside native pool",
                )
                rows.append((text, target, choices, eligible, evidence))
            results[kind][label] = summarize(kind, rows)
    return results


def verify(args):
    census_raw = normalized(args.census)
    edition_raw = normalized(args.report)
    audit_raw = normalized(args.verification)
    witness_raw = args.private_witness.read_bytes()
    edition, audit, witness = map(json.loads, (edition_raw, audit_raw, witness_raw))
    bindings = witness["bindings"]
    insist(
        edition["version"] == audit["version"] == witness["version"] == 1
        and digest(edition_raw) == audit["report_sha256_lf"]
        and digest(witness_raw)
        == audit["private_witness_sha256"]
        == edition["private_witness_sha256"]
        and bindings == edition["bindings"]
        and digest(census_raw) == bindings["census_sha256_lf"]
        and bindings["context_manifest_sha256"] == audit["context_manifest_sha256"]
        and audit["verified_outcomes"] == len(KINDS) * audit["verified_works"],
        "Edition provenance differs",
    )
    report = {
        "version": 1,
        "scope": "Prespecified decisions from the exposed publisher edition replay",
        "edition_report_sha256_lf": digest(edition_raw),
        "edition_verification_sha256_lf": digest(audit_raw),
        "conditions": replay(args, json.loads(census_raw), witness, audit),
    }
    raw = normalized(args.diagnosis)
    insist(
        report == json.loads(raw),
        "Independent vote reconstruction differs from the diagnosis",
    )
    return {
        "version": 1,
        "diagnosis_sha256_lf": digest(raw),
        "conditions": report["conditions"],
        "checked_works": audit["verified_works"],
        "checked_condition_inputs": audit["verified_outcomes"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    validation = Path(__file__).resolve().parent
    data = validation.parent / ".local-data"
    study = data / "clean-passage-v1"
    defaults = {
        "census": validation / "lexinorm-clean-passage-census.json",
        "report": validation / "lexinorm-edition-context-results.json",
        "verification": validation / "lexinorm-edition-context-verification.json",
        "private-witness": study / "edition-context-witness-v1.json",
        "sample-directory": study / "run",
        "complement-directory": study / "complement",
        "cache": study / "cache",
        "corpus": data / "software-context/corpus.jsonl",
        "data-dir": data,
        "rfc-index": data / "rfc-context/context.sqlite3",
    }
    for name, path in defaults.items():
        parser.add_argument("--" + name, type=Path, default=path)
    for name in ("diagnosis", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    try:
        result = verify(args)
        with args.output.open("x", encoding="utf-8", newline="\n") as dest:
            dest.write(json.dumps(result, indent=2, sort_keys=True) + "\n")
    except (
        OSError,
        ET.ParseError,
        IndexError,
        KeyError,
        TypeError,
        ValueError,
    ) as error:
        parser.exit(2, f"Edition vote verification failed: {error}\n")


if __name__ == "__main__":
    main()
