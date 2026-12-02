"""Independently reconstruct the frozen OCR context guard comparison."""

import argparse
import json
from pathlib import Path
from string import ascii_letters, punctuation
from zlib import crc32

from lexinorm_ranked_gaps import CORPUS_COUNTS, CORPUS_SHA256, load_corpus
from verify_icdar_readable_distance import (
    AUDIT_SHA,
    DIRECTIONS,
    LISTING_SHA,
    OUTCOMES,
    REPORT_SHA,
    RESERVATION_SHA,
    WITNESS_SHA,
    coordinate_map,
    digest,
    distance,
    insist,
    parse,
    read_json,
    readable_runs,
    transform,
)

from spelling_checker.gap_model import GapModel

DICTIONARY_SHA = "82b313f28d10abc16d456df0354f55e02692768e287242b469463fa02105cbd4"
READABLE_SHA = "bb52a4fac13c5572122183e0ae0ca481414651f91b20b95f57ee983671b6ab8e"
ARMS = ("copy", "rfc", "guard", "native", "hash")
LABELS = ("incomplete", "low_coverage", "retained")
FLANKS = ("concordant", "discordant", "unreadable")
ANCHORS = ("anchor_gains", "anchor_losses", "anchor_unscorable")


def lexicon(raw):
    words = set()
    for line in raw.decode("utf-8").splitlines():
        term, _, count = line.rpartition("|")
        if not term or any(char not in ascii_letters for char in term):
            continue
        try:
            if int(count) > 0:
                words.add(term.lower())
        except ValueError:
            continue
    return words


def split_fields(text):
    """Find whitespace-delimited fields and map every field character to its index."""
    words = []
    positions = {}
    end = 0
    for token in text.split():
        start = text.index(token, end)
        end = start + len(token)
        positions.update(dict.fromkeys(range(start, end), len(words)))
        words.append(token)
    return words, positions


def observed_text(raw):
    first, separator, _ = raw.partition(b"\n")
    line = first.removesuffix(b"\r").decode("utf-8-sig")
    marker, close, text = line.partition("]")
    insist(separator and close and marker == "[OCR_toInput", "Missing literal OCR")
    return text


def label(offset, present, words, positions, dictionary):
    left = positions[offset - 1]
    right = positions[offset + present]
    if left < 2 or right + 2 >= len(words):
        return "incomplete"
    neighbors = words[left - 2 : left] + words[right + 1 : right + 3]
    hits = sum(word.strip(punctuation).lower() in dictionary for word in neighbors)
    return "retained" if hits >= 3 else "low_coverage"


def choose(paths, features, native_keys):
    """Match the guard's issuance in each direction over the frozen candidate pool."""
    guard = [key for key, reason in features.items() if reason == "retained"]

    def hash_rank(key):
        member, offset, present = key
        path = paths[member]
        return (
            digest(
                f"LexiNorm-context-guard-v1|{path}|{offset}|{int(present)}".encode()
            ),
            path,
            offset,
        )

    native = []
    hashed = []
    for present in (False, True):
        limit = sum(row[2] == present for row in guard)
        direction = [key for key in features if key[2] == present]
        native.extend(sorted(direction, key=native_keys.__getitem__)[:limit])
        hashed.extend(sorted(direction, key=hash_rank)[:limit])
    result = [{arm: [] for arm in ARMS} for _ in paths]
    for arm, keys in zip(ARMS, ((), features, guard, native, hashed), strict=True):
        for member, offset, present in sorted(keys):
            result[member][arm].append((offset, present))
    return result


def blank_proxy():
    return {
        direction: {reason: dict.fromkeys(FLANKS, 0) for reason in LABELS}
        for direction in DIRECTIONS
    }


def measure(path, alignment, choices, labels):
    ocr, observed, gold = alignment
    pairs, columns = readable_runs(observed, gold)
    coordinates = coordinate_map(ocr, observed, gold, columns)
    original_columns = [i for i, char in enumerate(observed) if char != "@"]
    before = [distance(text, reference) for text, reference in pairs]
    proxy = blank_proxy()
    for offset, present in choices["rfc"]:
        low, high = original_columns[offset - 1], original_columns[offset + present]
        if "#" in gold[low : high + 1]:
            concordance = "unreadable"
        elif gold[low] != ocr[offset - 1] or gold[high] != ocr[offset + present]:
            concordance = "discordant"
        else:
            concordance = "concordant"
        proxy[DIRECTIONS[present]][labels[offset, present]][concordance] += 1

    arms = {}
    isolated = dict.fromkeys(OUTCOMES, 0)
    for arm, edits in choices.items():
        issued = dict.fromkeys(DIRECTIONS, 0)
        readable = issued.copy()
        anchors = dict.fromkeys(ANCHORS, 0)
        by_run = {}
        for offset, present in edits:
            direction = DIRECTIONS[present]
            issued[direction] += 1
            local, scorable = coordinates[offset, present]
            if scorable:
                low = original_columns[offset - 1]
                high = original_columns[offset + present]
                expected = " " == gold[low + 1 : high].replace("@", "")
                anchors["anchor_losses" if expected == present else "anchor_gains"] += 1
            else:
                anchors["anchor_unscorable"] += 1
            if local is None:
                isolated["masked"] += arm == "guard"
                continue
            run, inside = local
            by_run.setdefault(run, []).append((inside, present))
            readable[direction] += 1
            if arm == "guard":
                source, reference = pairs[run]
                gain = before[run] - distance(
                    transform(source, [(inside, present)]), reference
                )
                insist(abs(gain) <= 1, "Singleton edit exceeded unit distance")
                isolated[{-1: "worsens", 0: "unchanged", 1: "improves"}[gain]] += 1
        total = sum(before)
        for run, toggles in by_run.items():
            source, reference = pairs[run]
            change = distance(transform(source, toggles), reference) - before[run]
            insist(abs(change) <= len(toggles), "Joint edit bound exceeded")
            total += change
        arms[arm] = {
            "issued": issued,
            "readable": readable,
            "distance": total,
            **anchors,
        }
    return {
        "path": path,
        "arms": arms,
        "proxy": proxy,
        "guard_isolated": isolated,
        "readable_reference_chars": sum(len(reference) for _, reference in pairs),
    }


def summarize(members):
    reference = sum(member["readable_reference_chars"] for member in members)
    isolated = {
        outcome: sum(row["guard_isolated"][outcome] for row in members)
        for outcome in OUTCOMES
    }
    proxy = blank_proxy()
    for direction, reasons in proxy.items():
        for reason, counts in reasons.items():
            for flank in counts:
                counts[flank] = sum(
                    row["proxy"][direction][reason][flank] for row in members
                )
    arms = {}
    for arm in ARMS:
        rows = [member["arms"][arm] for member in members]
        changes = [
            member["arms"]["copy"]["distance"] - row["distance"]
            for member, row in zip(members, rows, strict=True)
        ]
        arms[arm] = {
            category: {
                direction: sum(row[category][direction] for row in rows)
                for direction in DIRECTIONS
            }
            for category in ("issued", "readable")
        }
        arms[arm].update(
            {
                metric: sum(row[metric] for row in rows)
                for metric in ("distance", *ANCHORS)
            }
        )
        arms[arm]["reduction"] = sum(changes)
        arms[arm]["member_outcomes"] = {
            "improved": sum(change > 0 for change in changes),
            "tied": changes.count(0),
            "worsened": sum(change < 0 for change in changes),
        }
    guard = arms["guard"]
    criteria = {
        "selective": 0
        < sum(guard["issued"].values())
        < sum(arms["rfc"]["issued"].values()),
        "all_issued_readable": all(
            row["issued"] == row["readable"] for row in arms.values()
        ),
        "direction_matched": all(
            arms[arm]["issued"] == guard["issued"] for arm in ("native", "hash")
        ),
        "beats_copy": guard["distance"] < arms["copy"]["distance"],
        "beats_native": guard["distance"] < arms["native"]["distance"],
        "beats_hash": guard["distance"] < arms["hash"]["distance"],
        "retains_three_helpful": isolated["improves"] >= 3,
    }
    if not (
        reference and criteria["all_issued_readable"] and criteria["direction_matched"]
    ):
        status = "INDETERMINATE"
    else:
        status = "PASS" if all(criteria.values()) else "FAIL"
    return {
        "arms": arms,
        "proxy": proxy,
        "guard_isolated": isolated,
        "readable_reference_chars": reference,
        "criteria": criteria,
        "status": status,
    }


def check_report(target, expected):
    """Reject any altered member, aggregate, scope or verdict."""
    keys = ["members", "arms", "proxy", "guard_isolated", "criteria", "status"]
    for key in keys:
        insist(target.get(key) == expected[key], f"Independent {key} differs")
    insist(
        json.dumps(target, sort_keys=True) == json.dumps(expected, sort_keys=True),
        "Independent report differs",
    )


def frozen_inputs(args):
    historical, _ = read_json(args.endorsement, REPORT_SHA)
    audit, _ = read_json(args.endorsement_verification, AUDIT_SHA)
    listing, _ = read_json(args.listing, LISTING_SHA, normalize=False)
    witness, _ = read_json(args.private_witness, WITNESS_SHA, normalize=False)
    readable, _ = read_json(args.readable, READABLE_SHA)
    paths = [row["path"] for row in listing]
    insist(
        len(paths) == audit["checked_members"] == 48
        and paths == sorted(set(paths))
        and historical["bindings"] == witness["bindings"]
        and historical["bindings"]["listing_sha256"] == LISTING_SHA
        and historical["private_witness_sha256"]
        == audit["private_witness_sha256"]
        == WITNESS_SHA
        and audit["report_sha256_lf"] == REPORT_SHA
        and readable["bindings"]["reservation_sha256_lf"] == RESERVATION_SHA
        and all(
            [row["path"] for row in data["members"]] == paths
            for data in (historical, witness, readable)
        ),
        "Frozen evidence scope is inconsistent",
    )
    return listing, witness, readable


def verify(args):
    listing, witness, readable = frozen_inputs(args)
    reference_dictionary = args.dictionary.read_bytes()
    insist(digest(reference_dictionary) == DICTIONARY_SHA, "Dictionary digest differs")
    words = lexicon(reference_dictionary)
    corpus = args.corpus.read_bytes()
    insist(digest(corpus) == CORPUS_SHA256, "Ranking corpus digest differs")
    count, texts = load_corpus(corpus)
    insist((count, len(texts)) == CORPUS_COUNTS, "Ranking corpus counts differ")
    ranker = GapModel.fit(texts)
    features, native_keys = {}, {}
    members_raw, labels = [], []
    for index, (entry, trace) in enumerate(
        zip(listing, witness["members"], strict=True)
    ):
        raw = (args.data_root / entry["path"]).read_bytes()
        insist(
            len(raw) == entry["bytes"]
            and f"{crc32(raw):08x}" == entry["crc32"]
            and digest(raw) == trace["member_sha256"],
            "Frozen member bytes differ",
        )
        ocr = observed_text(raw)
        members_raw.append(raw)
        insist(digest(ocr.encode()) == trace["ocr_sha256"], "OCR digest differs")
        fields, positions = split_fields(ocr)
        # Protected spans only remove candidates from native ranking. The frozen
        # witness already requires the listed coordinates to survive protection.
        ranks = {
            (row.offset, row.present): (
                -row.odds,
                -row.support,
                -row.radius,
                index,
                row.offset,
            )
            for row in ranker.rank(ocr)
            if row.high_confidence
        }
        reasons = {}
        for offset, present in trace["choices"]["rfc"]:
            key = index, offset, present
            insist(
                type(offset) is int
                and type(present) is bool
                and key not in features
                and (offset, present) in ranks,
                "Duplicate or stale RFC coordinate",
            )
            reason = label(offset, present, fields, positions, words)
            reasons[offset, present] = reason
            features[key] = reason
            native_keys[key] = ranks[offset, present]
        labels.append(reasons)
    insist(len(features) == 24, "Unexpected number of RFC toggles")
    paths = [row["path"] for row in listing]
    choices = choose(paths, features, native_keys)
    members = [
        measure(path, parse(raw), policies, reasons)
        for path, raw, policies, reasons in zip(
            paths, members_raw, choices, labels, strict=True
        )
    ]
    for member, prior in zip(members, readable["members"], strict=True):
        insist(
            member["readable_reference_chars"] == prior["reference_chars"]
            and all(
                member["arms"][arm]["distance"] == prior["arms"][arm]["distance"]
                for arm in ("copy", "rfc")
            ),
            "Frozen copy/RFC distances did not replay",
        )
    summary = summarize(members)
    bindings = {
        **readable["bindings"],
        "readable_report_sha256_lf": READABLE_SHA,
        "context_dictionary_sha256": DICTIONARY_SHA,
    }
    target, digest_report = read_json(args.report)
    check_report(
        target, {"version": 1, "bindings": bindings, "members": members, **summary}
    )
    return {
        "version": 1,
        "status": summary["status"],
        "checked_members": len(members),
        "checked_rfc_edits": len(features),
        "guard_report_sha256_lf": digest_report,
        "private_witness_sha256": WITNESS_SHA,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    validation = Path(__file__).resolve().parent
    data = validation.parent / ".local-data"
    icdar = data / "icdar-2019-intake"
    for name, path in {
        "data-root": icdar,
        "listing": icdar / "english-members.json",
        "endorsement": validation / "lexinorm-icdar-endorsement.json",
        "endorsement-verification": validation
        / "lexinorm-icdar-endorsement-verification.json",
        "readable": validation / "lexinorm-icdar-readable-distance.json",
        "dictionary": data / "improved_symspell_dict.txt",
        "corpus": data / "software-context/corpus.jsonl",
        "private-witness": data / "ranked-gaps/icdar-endorsement-v1.json",
    }.items():
        parser.add_argument("--" + name, type=Path, default=path)
    for name in ("report", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    try:
        insist(not args.output.exists(), "Use a fresh attestation path")
        result = verify(args)
        with args.output.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(result, indent=2, sort_keys=True) + "\n")
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(2, f"Independent OCR context guard verification failed: {error}\n")


if __name__ == "__main__":
    main()
