"""Measure exact edit distance on readable runs of frozen ICDAR alignments."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from icdar_endorsement import CONTROLS, read_member_bytes
from lexinorm_clean_work_probe import write_json
from lexinorm_icdar_gaps import DIRECTIONS, RESERVATION, load_listing, parse_alignment
from verify_clean_passage import digest

from spelling_checker.gap_model import Gap, apply_gaps, eligible_gaps

REPORT_SHA = "28751412d91cfb9ce0b042a1e7c4a6f10703de93ee0d4a907dac58b98de272ed"
WITNESS_SHA = "0e83fea94765e70d7d904e5bc56bcde17a8a8a70253cfccbf43ad23c5380a7f6"
AUDIT_SHA = "d79dd4fe4b0f85c1f87078429cf15746b45047452041b1c92969fb9d71c15fa9"
RESERVATION_SHA = "54d97e414dea2ff596531e81395a6176139d418a4b7a8aeea533e9f34342d884"
ARMS = ("copy", "rfc", *CONTROLS, "unrestricted")


def distance(source, reference):
    """Exact unit-cost Levenshtein distance via the Myers bit-vector recurrence."""
    if len(source) < len(reference):
        source, reference = reference, source
    if not reference:
        return len(source)
    masks = {}
    for i, char in enumerate(reference):
        masks[char] = masks.get(char, 0) | (1 << i)
    high_bit = 1 << (len(reference) - 1)
    positive, negative = ~0, 0
    score = len(reference)
    for char in source:
        equal = masks.get(char, 0)
        vertical = equal | negative
        horizontal = (((equal & positive) + positive) ^ positive) | equal
        rise = negative | ~(horizontal | positive)
        fall = positive & horizontal
        score += bool(rise & high_bit) - bool(fall & high_bit)
        rise = (rise << 1) | 1
        fall <<= 1
        positive = fall | ~(vertical | rise)
        negative = rise & vertical
    return score


def split_readable(alignment):
    runs = []
    positions = {}
    ocr_shift = 0
    end = 0
    for part in re.finditer(r"[^#]+", alignment.gold_aligned):
        start, stop = part.span()
        ocr_shift += sum(char != "@" for char in alignment.ocr_aligned[end:start])
        observed = alignment.ocr_aligned[start:stop]
        local = 0
        for char in observed:
            if char != "@":
                positions[ocr_shift + local] = (len(runs), local)
                local += 1
        runs.append((observed.replace("@", ""), part.group().replace("@", "")))
        ocr_shift += local
        end = stop
    return runs, positions


def new_issued():
    return {direction: {"kept": 0, "excluded": 0} for direction in DIRECTIONS}


def readable_edits(edits, eligible, positions, size):
    per_run = [[] for _ in range(size)]
    issued = new_issued()
    seen = set()
    for offset, present in edits:
        if (
            type(offset) is not int
            or type(present) is not bool
            or Gap(offset, present) not in eligible
            or offset in seen
        ):
            raise ValueError("Invalid original OCR toggle")
        seen.add(offset)
        direction = "delete_space" if present else "insert_space"
        left = positions.get(offset - 1)
        right = positions.get(offset + present)
        if left is not None and right is not None and left[0] == right[0]:
            run, left_offset = left
            per_run[run].append((left_offset + 1, present, offset))
            issued[direction]["kept"] += 1
        else:
            issued[direction]["excluded"] += 1
    return per_run, issued


def earlier_units(alignment, edits):
    columns = [i for i, char in enumerate(alignment.ocr_aligned) if char != "@"]
    labels = {}
    for offset, present in edits:
        left, right = offset - 1, offset + present
        start, stop = columns[left], columns[right]
        gold = alignment.gold_aligned
        scored = (
            gold[start] == alignment.ocr[left]
            and gold[stop] == alignment.ocr[right]
            and gold[start + 1 : stop].replace("@", "") in ("", " ")
        )
        labels[offset] = "scorable" if scored else "unscorable"
    return labels


def measure_member(path, alignment, choices):
    if choices["copy"] or set(choices) != set(ARMS):
        raise ValueError("Unexpected frozen policies")
    runs, positions = split_readable(alignment)
    eligible = set(eligible_gaps(alignment.ocr))
    copy_distances = [distance(text, reference) for text, reference in runs]
    isolated = {
        group: dict.fromkeys(("improves", "unchanged", "worsens", "masked"), 0)
        for group in ("scorable", "unscorable")
    }
    arms = {}
    for arm, edits in choices.items():
        by_run, issued = readable_edits(edits, eligible, positions, len(runs))
        total_distance = sum(copy_distances)
        scored_offsets = set()
        rfc_groups = earlier_units(alignment, edits) if arm == "rfc" else {}
        for i, edit_run in enumerate(by_run):
            if not edit_run:
                continue
            source, reference = runs[i]
            original = copy_distances[i]
            toggles = [Gap(offset, present) for offset, present, _ in edit_run]
            total_distance += (
                distance(apply_gaps(source, toggles), reference) - original
            )
            if arm == "rfc":
                for toggle, (_, _, original_offset) in zip(
                    toggles, edit_run, strict=True
                ):
                    effect = original - distance(
                        apply_gaps(source, [toggle]), reference
                    )
                    if effect not in (-1, 0, 1):
                        raise ValueError("Isolated toggle exceeds the unit edit bound")
                    isolated[rfc_groups[original_offset]][
                        {-1: "worsens", 0: "unchanged", 1: "improves"}[effect]
                    ] += 1
                    scored_offsets.add(original_offset)
        for offset in rfc_groups.keys() - scored_offsets:
            isolated[rfc_groups[offset]]["masked"] += 1
        arms[arm] = {"distance": total_distance, "edits": issued}
    return {
        "path": path,
        "readable_runs": len(runs),
        "marker_free": "#" not in alignment.gold_aligned,
        "reference_chars": sum(len(reference) for _, reference in runs),
        "arms": arms,
        "rfc_isolated": isolated,
    }


def edit_total(members, arm, direction, key):
    return sum(member["arms"][arm]["edits"][direction][key] for member in members)


def summarize(members):
    readable_reference = sum(member["reference_chars"] for member in members)
    marker_free = [member for member in members if member["marker_free"]]
    marker_free_reference = sum(member["reference_chars"] for member in marker_free)
    arms = {}
    for arm in ARMS:
        outcomes = dict.fromkeys(("positive", "tied", "negative"), 0)
        for member in members:
            difference = (
                member["arms"]["copy"]["distance"] - member["arms"][arm]["distance"]
            )
            outcomes[
                (
                    "positive"
                    if difference > 0
                    else "negative" if difference < 0 else "tied"
                )
            ] += 1
        arms[arm] = {
            "readable_distance": sum(
                member["arms"][arm]["distance"] for member in members
            ),
            "marker_free_distance": sum(
                member["arms"][arm]["distance"] for member in marker_free
            ),
            "edits": {
                direction: {
                    key: edit_total(members, arm, direction, key)
                    for key in ("kept", "excluded")
                }
                for direction in DIRECTIONS
            },
            "member_outcomes_vs_copy": outcomes,
        }
    contrasts = {}
    for baseline in ("copy", *CONTROLS):
        by_member = [
            item["arms"][baseline]["distance"] - item["arms"]["rfc"]["distance"]
            for item in members
        ]
        contrasts[baseline] = {
            "distance_reduction": sum(by_member),
            "marker_free_distance_reduction": arms[baseline]["marker_free_distance"]
            - arms["rfc"]["marker_free_distance"],
            "member_outcomes": {
                "positive": sum(delta > 0 for delta in by_member),
                "tied": sum(delta == 0 for delta in by_member),
                "negative": sum(delta < 0 for delta in by_member),
            },
        }
    criteria = {
        baseline: outcome["distance_reduction"] > 0
        for baseline, outcome in contrasts.items()
    }
    usable = readable_reference and any(
        row["kept"] for row in arms["rfc"]["edits"].values()
    )
    isolated = {name: Counter() for name in ("scorable", "unscorable")}
    for member in members:
        for group, counts in member["rfc_isolated"].items():
            isolated[group].update(counts)
    return {
        "readable_reference_chars": readable_reference,
        "marker_free_members": len(marker_free),
        "marker_free_reference_chars": marker_free_reference,
        "arms": arms,
        "contrasts": contrasts,
        "rfc_isolated": isolated,
        "criteria": criteria,
        "status": (
            "INDETERMINATE"
            if not usable
            else "PASS" if all(criteria.values()) else "FAIL"
        ),
    }


def pinned_json(path, sha, *, normalize=False):
    raw = path.read_bytes()
    if normalize:
        raw = raw.replace(b"\r\n", b"\n")
    if digest(raw) != sha:
        raise ValueError("Pinned input SHA-256 differs")
    return json.loads(raw)


def run(args):
    old = pinned_json(args.report, REPORT_SHA, normalize=True)
    audit = pinned_json(args.verification, AUDIT_SHA, normalize=True)
    witness = pinned_json(args.private_witness, WITNESS_SHA)
    reservation = pinned_json(RESERVATION, RESERVATION_SHA, normalize=True)[
        "reserved_members"
    ]
    if (
        old["version"] != witness["version"]
        or old["bindings"] != witness["bindings"]
        or old["bindings"]["listing_sha256"] != reservation["listing_sha256"]
        or old["private_witness_sha256"] != audit["private_witness_sha256"]
        or audit["private_witness_sha256"] != WITNESS_SHA
        or audit["report_sha256_lf"] != REPORT_SHA
        or audit["checked_members"] != 48
        or old["rfc_issuance"] <= 0
        or any(
            sum(row["edits"] for row in old["arms"][arm]["directions"].values())
            != old["rfc_issuance"]
            for arm in CONTROLS
        )
    ):
        raise ValueError("Endorsement evidence bindings disagree")
    listing = load_listing(args.listing.read_bytes(), reservation)
    raw_members = read_member_bytes(args.data_root, listing)
    members = []
    triples = zip(listing, raw_members, witness["members"], old["members"], strict=True)
    for record, raw, decision, prior in triples:
        alignment = parse_alignment(raw)
        if (
            decision["path"] != record["path"]
            or prior["path"] != record["path"]
            or decision["member_sha256"] != digest(raw)
            or decision["ocr_sha256"] != digest(alignment.ocr.encode())
        ):
            raise ValueError("Frozen member order or bytes differ")
        member = measure_member(record["path"], alignment, decision["choices"])
        for arm, result in member["arms"].items():
            if any(
                sum(c.values()) != prior["arms"][arm][direction]["edits"]
                for direction, c in result["edits"].items()
            ):
                raise ValueError("Projection did not account for every frozen edit")
        members.append(member)
    return {
        "version": 1,
        "bindings": {
            "endorsement_report_sha256_lf": REPORT_SHA,
            "endorsement_verification_sha256_lf": AUDIT_SHA,
            "private_witness_sha256": WITNESS_SHA,
            "reservation_sha256_lf": RESERVATION_SHA,
            "listing_sha256": reservation["listing_sha256"],
        },
        "members": members,
        **summarize(members),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    validation = Path(__file__).resolve().parent
    data = validation.parent / ".local-data"
    icdar = data / "icdar-2019-intake"
    defaults = {
        "data-root": icdar,
        "listing": icdar / "english-members.json",
        "report": validation / "lexinorm-icdar-endorsement.json",
        "verification": validation / "lexinorm-icdar-endorsement-verification.json",
        "private-witness": data / "ranked-gaps/icdar-endorsement-v1.json",
    }
    for flag, path in defaults.items():
        parser.add_argument("--" + flag, type=Path, default=path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.output.exists():
            raise ValueError("Use a fresh result path")
        write_json(args.output, run(args))
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(2, f"ICDAR readable-distance audit failed: {error}\n")


if __name__ == "__main__":
    main()
