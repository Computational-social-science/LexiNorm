"""Compare an OCR-only context guard within the frozen ICDAR RFC proposals."""

import argparse
import re
from collections import Counter
from pathlib import Path
from string import punctuation

from icdar_endorsement import literal_ocr, read_member_bytes
from icdar_readable_distance import (
    AUDIT_SHA,
    REPORT_SHA,
    RESERVATION_SHA,
    WITNESS_SHA,
)
from icdar_readable_distance import measure_member as measure_readable
from icdar_readable_distance import (
    pinned_json,
)
from lexinorm_clean_work_probe import frozen_resources, write_json
from lexinorm_icdar_gaps import (
    DIRECTIONS,
    RESERVATION,
    load_listing,
    parse_alignment,
    score_alignment,
)
from verify_clean_passage import digest

from spelling_checker.gap_model import Gap

READABLE_SHA = "bb52a4fac13c5572122183e0ae0ca481414651f91b20b95f57ee983671b6ab8e"
DICTIONARY_SHA = "82b313f28d10abc16d456df0354f55e02692768e287242b469463fa02105cbd4"
ARMS = ("copy", "rfc", "guard", "native", "hash")
REASONS = ("incomplete", "low_coverage", "retained")
TRUTH = ("concordant", "discordant", "unreadable")
EFFECTS = ("improves", "unchanged", "worsens", "masked")
ANCHOR = {
    "gains": "anchor_gains",
    "losses": "anchor_losses",
    "unscorable_edits": "anchor_unscorable",
}
WORD = re.compile(r"[A-Za-z]+")
FIELD = re.compile(r"\S+")


def load_dictionary(raw):
    if digest(raw) != DICTIONARY_SHA:
        raise ValueError("Frozen context dictionary SHA-256 differs")
    return dictionary_words(raw.decode("utf-8"))


def dictionary_words(text):
    words = set()
    for line in text.splitlines():
        word, _, count = line.rpartition("|")
        if WORD.fullmatch(word):
            try:
                if int(count) > 0:
                    words.add(word.lower())
            except ValueError:
                continue
    return words


def context_reason(text, gap, dictionary):
    offset, present = gap.offset, gap.present
    if type(offset) is not int or type(present) is not bool:
        raise ValueError("Invalid original OCR gap")
    left, right = offset - 1, offset + present
    if (
        not 0 <= left < right < len(text)
        or not WORD.fullmatch(text[left])
        or not WORD.fullmatch(text[right])
        or text[offset:right] != (" " if present else "")
    ):
        raise ValueError("Invalid original OCR gap")
    fields = list(FIELD.finditer(text))
    before = [match for match in fields if match.end() <= left]
    after = [match for match in fields if match.start() > right]
    if len(before) < 2 or len(after) < 2:
        return "incomplete"
    neighbors = [match.group().strip(punctuation) for match in before[-2:] + after[:2]]
    recognized = sum(
        word.lower() in dictionary for word in neighbors if WORD.fullmatch(word)
    )
    return "retained" if recognized >= 3 else "low_coverage"


def direction(gap):
    return "delete_space" if gap.present else "insert_space"


def hash_key(path, gap):
    seed = f"LexiNorm-context-guard-v1|{path}|{gap.offset}|{int(gap.present)}"
    return digest(seed.encode("utf-8")), path, gap.offset


def choose(paths, texts, proposals, ranks, dictionary):
    """Select from literal OCR before opening any evaluation references."""
    groups = []
    policies = []
    candidates = {name: [] for name in DIRECTIONS}
    for index, (path, text, gaps, ranked) in enumerate(
        zip(paths, texts, proposals, ranks, strict=True)
    ):
        if len(gaps) != len({gap.offset for gap in gaps}):
            raise ValueError("Repeated RFC proposal coordinate")
        reasons = {gap: context_reason(text, gap, dictionary) for gap in gaps}
        rank_keys = {
            row.gap: row.rank_key(index) for row in ranked if row.high_confidence
        }
        if not reasons.keys() <= rank_keys.keys():
            raise ValueError("Frozen proposal outside native high-confidence ranking")
        groups.append(reasons)
        policies.append(
            {
                "copy": [],
                "rfc": gaps,
                "guard": [
                    gap for gap, reason in reasons.items() if reason == "retained"
                ],
                "native": [],
                "hash": [],
            }
        )
        for gap in gaps:
            candidates[direction(gap)].append(
                (index, gap, rank_keys[gap], hash_key(path, gap))
            )
    for pool in candidates.values():
        budget = sum(groups[index][gap] == "retained" for index, gap, *_ in pool)
        for arm, key in (("native", 2), ("hash", 3)):
            for index, gap, *_ in sorted(pool, key=lambda entry: entry[key])[:budget]:
                policies[index][arm].append(gap)
    return policies, groups


def empty_proxy():
    return {
        side: {reason: dict.fromkeys(TRUTH, 0) for reason in REASONS}
        for side in DIRECTIONS
    }


def flank_status(alignment, columns, gap):
    left, right = gap.offset - 1, gap.offset + gap.present
    if not 0 <= left < right < len(columns):
        return "unreadable"
    start, end = columns[left], columns[right]
    gold = alignment.gold_aligned
    if "#" in gold[start : end + 1]:
        return "unreadable"
    if gold[start] != alignment.ocr[left] or gold[end] != alignment.ocr[right]:
        return "discordant"
    return "concordant"


def measure(path, alignment, policies, reasons):
    if reasons.keys() != set(policies["rfc"]):
        raise ValueError("Every RFC proposal requires a context reason")
    columns = [i for i, char in enumerate(alignment.ocr_aligned) if char != "@"]
    proxy = empty_proxy()
    for gap, reason in reasons.items():
        proxy[direction(gap)][reason][flank_status(alignment, columns, gap)] += 1
    # Reuse the exact readable scorer. Its RFC slot also computes isolated effects.
    slots = dict(zip(ARMS, ("copy", "unrestricted", "rfc", "local", "allocation")))
    readable = measure_readable(
        path,
        alignment,
        {
            slots[arm]: [(gap.offset, gap.present) for gap in gaps]
            for arm, gaps in policies.items()
        },
    )
    arms = {}
    for arm, gaps in policies.items():
        score = readable["arms"][slots[arm]]
        anchor = score_alignment(alignment, gaps)
        arms[arm] = {
            "issued": {side: row["edits"] for side, row in anchor.items()},
            "readable": {side: row["kept"] for side, row in score["edits"].items()},
            "distance": score["distance"],
            **{
                label: sum(row[key] for row in anchor.values())
                for key, label in ANCHOR.items()
            },
        }
    return {
        "path": path,
        "readable_reference_chars": readable["reference_chars"],
        "arms": arms,
        "proxy": proxy,
        "guard_isolated": {
            effect: sum(row[effect] for row in readable["rfc_isolated"].values())
            for effect in EFFECTS
        },
    }


def summarize(members):
    arms = {}
    for name in ARMS:
        rows = [member["arms"][name] for member in members]
        differences = [
            member["arms"]["copy"]["distance"] - row["distance"]
            for member, row in zip(members, rows, strict=True)
        ]
        arms[name] = {
            kind: {side: sum(row[kind][side] for row in rows) for side in DIRECTIONS}
            for kind in ("issued", "readable")
        }
        arms[name].update(
            {
                key: sum(row[key] for row in rows)
                for key in ("distance", *ANCHOR.values())
            },
            reduction=sum(differences),
            member_outcomes={
                "improved": sum(net > 0 for net in differences),
                "tied": differences.count(0),
                "worsened": sum(net < 0 for net in differences),
            },
        )
    proxy = empty_proxy()
    isolated = Counter(dict.fromkeys(EFFECTS, 0))
    for member in members:
        isolated.update(member["guard_isolated"])
        for side in DIRECTIONS:
            for reason in REASONS:
                for label in TRUTH:
                    proxy[side][reason][label] += member["proxy"][side][reason][label]
    reference = sum(member["readable_reference_chars"] for member in members)
    kept = arms["guard"]
    criteria = {
        "selective": 0
        < sum(kept["issued"].values())
        < sum(arms["rfc"]["issued"].values()),
        "all_issued_readable": all(
            row["issued"] == row["readable"] for row in arms.values()
        ),
        "direction_matched": all(
            kept["issued"] == arms[name]["issued"] for name in ("native", "hash")
        ),
        **{
            f"beats_{name}": kept["distance"] < arms[name]["distance"]
            for name in ("copy", "native", "hash")
        },
        "retains_three_helpful": isolated["improves"] >= 3,
    }
    usable = (
        reference and criteria["all_issued_readable"] and criteria["direction_matched"]
    )
    return {
        "readable_reference_chars": reference,
        "arms": arms,
        "proxy": proxy,
        "guard_isolated": dict(isolated),
        "criteria": criteria,
        "status": (
            "INDETERMINATE"
            if not usable
            else "PASS" if all(criteria.values()) else "FAIL"
        ),
    }


def run(args):
    old = pinned_json(args.report, REPORT_SHA, normalize=True)
    audit = pinned_json(args.verification, AUDIT_SHA, normalize=True)
    prior = pinned_json(args.readable, READABLE_SHA, normalize=True)
    witness = pinned_json(args.private_witness, WITNESS_SHA)
    reservation = pinned_json(RESERVATION, RESERVATION_SHA, normalize=True)[
        "reserved_members"
    ]
    listing = load_listing(args.listing.read_bytes(), reservation)
    raws = read_member_bytes(args.data_root, listing)
    texts = [literal_ocr(raw) for raw in raws]
    paths = [row["path"] for row in listing]
    proposals = []
    for path, raw, text, row in zip(
        paths, raws, texts, witness["members"], strict=True
    ):
        if (
            path != row["path"]
            or digest(raw) != row["member_sha256"]
            or digest(text.encode("utf-8")) != row["ocr_sha256"]
        ):
            raise ValueError("Frozen member order or bytes differ")
        proposals.append([Gap(*coordinate) for coordinate in row["choices"]["rfc"]])
    if (
        len(paths) != audit["checked_members"]
        or len(paths) != 48
        or old["bindings"] != witness["bindings"]
        or old["bindings"]["listing_sha256"] != reservation["listing_sha256"]
        or old["private_witness_sha256"] != WITNESS_SHA
        or audit["private_witness_sha256"] != WITNESS_SHA
        or audit["report_sha256_lf"] != REPORT_SHA
        or prior["bindings"]["listing_sha256"] != reservation["listing_sha256"]
        or prior["bindings"]["reservation_sha256_lf"] != RESERVATION_SHA
        or old["rfc_issuance"] != 24
        or sum(map(len, proposals)) != 24
    ):
        raise ValueError("Frozen comparison scope differs")
    dictionary = load_dictionary(args.dictionary.read_bytes())
    model, protected, _, _ = frozen_resources(args)
    ranks = [model.rank(text, protected(text)) for text in texts]
    policies, groups = choose(paths, texts, proposals, ranks, dictionary)

    members = []
    for path, raw, text, choices, reasons, baseline in zip(
        paths, raws, texts, policies, groups, prior["members"], strict=True
    ):
        alignment = parse_alignment(raw)
        if alignment.ocr != text or baseline["path"] != path:
            raise ValueError("Literal OCR or prior member sequence differs")
        member = measure(path, alignment, choices, reasons)
        if member["readable_reference_chars"] != baseline["reference_chars"] or any(
            member["arms"][arm]["distance"] != baseline["arms"][arm]["distance"]
            for arm in ("copy", "rfc")
        ):
            raise ValueError("Copy or RFC distance disagrees with frozen result")
        members.append(member)
    return {
        "version": 1,
        "bindings": {
            **prior["bindings"],
            "readable_report_sha256_lf": READABLE_SHA,
            "context_dictionary_sha256": DICTIONARY_SHA,
        },
        "members": members,
        **summarize(members),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    validation = Path(__file__).resolve().parent
    data = validation.parent / ".local-data"
    icdar = data / "icdar-2019-intake"
    for flag, path in {
        "data-root": icdar,
        "listing": icdar / "english-members.json",
        "report": validation / "lexinorm-icdar-endorsement.json",
        "verification": validation / "lexinorm-icdar-endorsement-verification.json",
        "readable": validation / "lexinorm-icdar-readable-distance.json",
        "private-witness": data / "ranked-gaps/icdar-endorsement-v1.json",
        "dictionary": data / "improved_symspell_dict.txt",
        "corpus": data / "software-context/corpus.jsonl",
        "data-dir": data,
        "rfc-index": data / "rfc-context/context.sqlite3",
    }.items():
        parser.add_argument("--" + flag, type=Path, default=path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.output.exists():
            raise ValueError("Use a fresh result path")
        write_json(args.output, run(args))
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(2, f"ICDAR context guard failed: {error}\n")


if __name__ == "__main__":
    main()
