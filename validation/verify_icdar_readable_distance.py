"""Verify readable-run scores on the frozen ICDAR endorsement coordinates."""

import argparse
import binascii
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path
from string import ascii_letters

LISTING_SHA = "e6136246ad2afaebd9a9ba295265780481e25ff0bcb5602b38ffc6c7a890a5b6"
REPORT_SHA = "28751412d91cfb9ce0b042a1e7c4a6f10703de93ee0d4a907dac58b98de272ed"
AUDIT_SHA = "d79dd4fe4b0f85c1f87078429cf15746b45047452041b1c92969fb9d71c15fa9"
WITNESS_SHA = "0e83fea94765e70d7d904e5bc56bcde17a8a8a70253cfccbf43ad23c5380a7f6"
RESERVATION_SHA = "54d97e414dea2ff596531e81395a6176139d418a4b7a8aeea533e9f34342d884"
DIRECTIONS = ("insert_space", "delete_space")
OUTCOMES = ("improves", "unchanged", "worsens", "masked")
ARMS = ("copy", "rfc", "local", "allocation", "unrestricted")


def insist(valid, message):
    if not valid:
        raise ValueError(message)


def digest(raw):
    return sha256(raw).hexdigest()


def band_distance(left, right, width):
    """Exact dynamic program over paths that stay within the given band."""
    outside = width + 1
    prev = dict(enumerate(range(min(len(right), width) + 1)))
    for i, a in enumerate(left, 1):
        curr = {0: i} if i <= width else {}
        start = max(1, i - width)
        stop = min(len(right), i + width)
        for j in range(start, stop + 1):
            value = min(
                prev.get(j, outside) + 1,
                curr.get(j - 1, outside) + 1,
                prev.get(j - 1, outside) + (a != right[j - 1]),
            )
            if value <= width:
                curr[j] = value
        if not curr:
            return outside
        prev = curr
    return prev.get(len(right), outside)


def distance(left, right):
    start = 0
    stop = min(len(left), len(right))
    while start < stop and left[start] == right[start]:
        start += 1
    left, right = left[start:], right[start:]
    end = 0
    stop = min(len(left), len(right))
    while end < stop and left[-1 - end] == right[-1 - end]:
        end += 1
    if end:
        left, right = left[:-end], right[:-end]
    if not left or not right:
        return max(len(left), len(right))
    width = max(1, abs(len(left) - len(right)))
    while True:
        result = band_distance(left, right, width)
        if result <= width:
            return result
        width = min(2 * width, max(len(left), len(right)))


def parse(raw):
    lines = raw.decode("utf-8-sig").replace("\r\n", "\n").removesuffix("\n").split("\n")
    insist(len(lines) == 3, "Incorrect number of alignment fields")
    labels, fields = [], []
    for line in lines:
        label, boundary, body = line.partition("]")
        insist(boundary, "Missing alignment field label")
        labels.append(label)
        fields.append(body)
    insist(
        labels[:2] == ["[OCR_toInput", "[OCR_aligned"]
        and labels[2] in ("[GS_aligned", "[ GS_aligned"),
        "Invalid alignment field labels",
    )
    ocr, observed, gold = fields
    insist(
        len(observed) == len(gold)
        and "@" not in ocr
        and observed.replace("@", "") == ocr,
        "OCR/alignment mismatch",
    )
    return ocr, observed, gold


def readable_runs(observed, gold):
    """Partition aligned columns and map source character offsets to run-local offsets."""
    pairs = []
    columns = [None] * len(observed.replace("@", ""))
    start = 0
    original_index = 0
    for stop in [i for i, target in enumerate(gold) if target == "#"] + [len(gold)]:
        if start < stop:
            section = observed[start:stop]
            reference = gold[start:stop].replace("@", "")
            body = section.replace("@", "")
            which = len(pairs)
            pairs.append((body, reference))
            for inside in range(len(body)):
                columns[original_index + inside] = (which, inside)
            original_index += len(body)
        if stop < len(observed) and observed[stop] != "@":
            original_index += 1
        start = stop + 1
    return pairs, columns


def coordinate_map(ocr, observed, gold, columns):
    original_columns = [column for column, glyph in enumerate(observed) if glyph != "@"]
    output = {}
    for offset in range(1, len(ocr)):
        present = ocr[offset] == " "
        right_offset = offset + present
        if right_offset >= len(ocr) or not (
            ocr[offset - 1] in ascii_letters and ocr[right_offset] in ascii_letters
        ):
            continue
        lo, hi = original_columns[offset - 1], original_columns[right_offset]
        between = gold[lo + 1 : hi].replace("@", "")
        scorable = (
            gold[lo] == ocr[offset - 1]
            and gold[hi] == ocr[right_offset]
            and between in ("", " ")
        )
        left, right = columns[offset - 1], columns[right_offset]
        run = None
        if left is not None and right is not None and left[0] == right[0]:
            insist(right[1] - left[1] == 1 + present, "Flank offsets disagree")
            run = (left[0], left[1] + 1)
        output[offset, present] = run, scorable
    return output


def transform(text, toggles):
    for index, present in sorted(toggles, reverse=True):
        text = text[:index] + ("" if present else " ") + text[index + present :]
    return text


def member_metrics(raw, choices):
    insist(
        set(choices) == set(ARMS) and not choices["copy"],
        "Missing or altered policy roster",
    )
    ocr, observed, gold = parse(raw)
    pairs, columns = readable_runs(observed, gold)
    coordinates = coordinate_map(ocr, observed, gold, columns)
    before = [distance(text, reference) for text, reference in pairs]
    outcomes = {
        name: Counter(dict.fromkeys(OUTCOMES, 0)) for name in ("scorable", "unscorable")
    }
    arms = {}
    sum_isolated = 0
    for policy, xs in choices.items():
        toggles = list(map(tuple, xs))
        insist(
            all(type(i) is int and type(p) is bool for i, p in toggles)
            and toggles == sorted(set(toggles))
            and set(toggles) <= coordinates.keys(),
            "Duplicate, stale or unordered coordinate",
        )
        edits = {name: {"kept": 0, "excluded": 0} for name in DIRECTIONS}
        by_run = {}
        for gap in toggles:
            _, present = gap
            local, scorable = coordinates[gap]
            edits[DIRECTIONS[present]]["kept" if local is not None else "excluded"] += 1
            if local is not None:
                run, offset = local
                by_run.setdefault(run, []).append((offset, present))
            if policy == "rfc":
                earlier = outcomes["scorable" if scorable else "unscorable"]
                if local is None:
                    earlier["masked"] += 1
                else:
                    text, reference = pairs[run]
                    gain = before[run] - distance(
                        transform(text, [(offset, present)]), reference
                    )
                    insist(abs(gain) <= 1, "Singleton edit exceeded unit distance")
                    earlier[
                        (
                            "improves"
                            if gain > 0
                            else "worsens" if gain < 0 else "unchanged"
                        )
                    ] += 1
                    sum_isolated += gain
        result = 0
        for run, (text, reference) in enumerate(pairs):
            if run not in by_run:
                result += before[run]
            else:
                current = distance(transform(text, by_run[run]), reference)
                insist(
                    abs(current - before[run]) <= len(by_run[run]),
                    "Joint edit bound exceeded",
                )
                result += current
        arms[policy] = {"distance": result, "edits": edits}
    return (
        {
            "readable_runs": len(pairs),
            "marker_free": "#" not in gold,
            "reference_chars": sum(len(reference) for _, reference in pairs),
            "arms": arms,
            "rfc_isolated": outcomes,
        },
        sum_isolated,
        digest(ocr.encode()),
    )


def contrast(members, base, active):
    diffs = [
        (
            item["arms"][base]["distance"] - item["arms"][active]["distance"],
            item["marker_free"],
        )
        for item in members
    ]
    states = Counter(dict.fromkeys(("positive", "tied", "negative"), 0))
    for delta, _ in diffs:
        states["positive" if delta > 0 else "negative" if delta < 0 else "tied"] += 1
    return {
        "distance_reduction": sum(delta for delta, _ in diffs),
        "marker_free_distance_reduction": sum(delta for delta, full in diffs if full),
        "member_outcomes": states,
    }


def summary(members):
    arms = {}
    for arm in ARMS:
        measurements = [item["arms"][arm] for item in members]
        arms[arm] = {
            "readable_distance": sum(row["distance"] for row in measurements),
            "marker_free_distance": sum(
                item["arms"][arm]["distance"] for item in members if item["marker_free"]
            ),
            "edits": {
                direction: {
                    status: sum(row["edits"][direction][status] for row in measurements)
                    for status in ("kept", "excluded")
                }
                for direction in DIRECTIONS
            },
            "member_outcomes_vs_copy": contrast(members, "copy", arm)[
                "member_outcomes"
            ],
        }
    comparisons = {
        base: contrast(members, base, "rfc") for base in ("copy", "local", "allocation")
    }
    criteria = {
        base: row["distance_reduction"] > 0 for base, row in comparisons.items()
    }
    ref_chars = sum(item["reference_chars"] for item in members)
    isolated = {
        group: {
            status: sum(item["rfc_isolated"][group][status] for item in members)
            for status in OUTCOMES
        }
        for group in ("scorable", "unscorable")
    }
    usable = ref_chars and any(row["kept"] for row in arms["rfc"]["edits"].values())
    return {
        "readable_reference_chars": ref_chars,
        "marker_free_members": sum(item["marker_free"] for item in members),
        "marker_free_reference_chars": sum(
            item["reference_chars"] for item in members if item["marker_free"]
        ),
        "arms": arms,
        "contrasts": comparisons,
        "rfc_isolated": isolated,
        "criteria": criteria,
        "status": (
            "INDETERMINATE"
            if not usable
            else "PASS" if all(criteria.values()) else "FAIL"
        ),
    }


def read_json(path, expected=None, *, normalize=True):
    raw = path.read_bytes()
    if normalize:
        raw = raw.replace(b"\r\n", b"\n")
    actual = digest(raw)
    insist(expected in (None, actual), "Pinned digest differs")
    return json.loads(raw), actual


def verify(args):
    previous, _ = read_json(args.report, REPORT_SHA)
    audit, _ = read_json(args.verification, AUDIT_SHA)
    witness, _ = read_json(args.private_witness, WITNESS_SHA, normalize=False)
    listing, _ = read_json(args.listing, LISTING_SHA, normalize=False)
    reservation_path = Path(__file__).with_name(
        "lexinorm-icdar-english-reservation.json"
    )
    reservation, _ = read_json(reservation_path, RESERVATION_SHA)
    target, target_hash = read_json(args.readable)
    paths = [row["path"] for row in listing]
    insist(
        reservation["reserved_members"]["listing_sha256"] == LISTING_SHA
        and previous["bindings"] == witness["bindings"]
        and previous["bindings"]["listing_sha256"] == LISTING_SHA
        and previous["private_witness_sha256"]
        == audit["private_witness_sha256"]
        == WITNESS_SHA
        and audit["report_sha256_lf"] == REPORT_SHA
        and len(paths) == audit["checked_members"] == 48
        and paths == sorted(set(paths))
        and sum(row["bytes"] for row in listing) == 198684
        and all(
            [row["path"] for row in item["members"]] == paths
            for item in (previous, witness, target)
        ),
        "Frozen inputs or result scope differ",
    )
    members = []
    interactions = 0
    isolated_gain = 0
    for record, trace, old, claim in zip(
        listing, witness["members"], previous["members"], target["members"], strict=True
    ):
        raw = (args.data_root / record["path"]).read_bytes()
        insist(
            len(raw) == record["bytes"]
            and f"{binascii.crc32(raw):08x}" == record["crc32"]
            and digest(raw) == trace["member_sha256"],
            "Frozen member bytes differ",
        )
        rows, isolated, original_hash = member_metrics(raw, trace["choices"])
        measured = {"path": record["path"], **rows}
        insist(
            measured == claim and original_hash == trace["ocr_sha256"],
            "Independent member distances differ",
        )
        insist(
            all(
                sum(counts.values()) == old["arms"][arm][direction]["edits"]
                for arm, row in measured["arms"].items()
                for direction, counts in row["edits"].items()
            ),
            "Projection did not partition prior issuance",
        )
        expected_unknown = sum(
            counts["unscorable_edits"] for counts in old["arms"]["rfc"].values()
        )
        insist(
            sum(rows["rfc_isolated"]["unscorable"].values()) == expected_unknown
            and sum(rows["rfc_isolated"]["scorable"].values())
            == len(trace["choices"]["rfc"]) - expected_unknown,
            "Old anchor eligibility does not recover",
        )
        isolated_gain += isolated
        interactions += (
            rows["arms"]["copy"]["distance"] - rows["arms"]["rfc"]["distance"]
            != isolated
        )
        members.append(measured)
    bindings = {
        "endorsement_report_sha256_lf": REPORT_SHA,
        "endorsement_verification_sha256_lf": AUDIT_SHA,
        "private_witness_sha256": WITNESS_SHA,
        "reservation_sha256_lf": RESERVATION_SHA,
        "listing_sha256": LISTING_SHA,
    }
    result = summary(members)
    insist(
        {"version": 1, "bindings": bindings, "members": members, **result} == target,
        "Independent pooled results differ",
    )
    insist(
        [
            sum(result["rfc_isolated"][group].values())
            for group in ("scorable", "unscorable")
        ]
        == [3, 21],
        "Expected 24 frozen RFC toggles split across registered earlier classes",
    )
    return {
        "version": 1,
        "status": result["status"],
        "checked_members": len(members),
        "checked_readable_runs": sum(row["readable_runs"] for row in members),
        "checked_isolated_rfc_edits": 24,
        "readable_report_sha256_lf": target_hash,
        "private_witness_sha256": WITNESS_SHA,
        "rfc_interactions": {
            "members_with_nonadditive_effects": interactions,
            "sum_isolated_reduction": isolated_gain,
            "joint_reduction": result["contrasts"]["copy"]["distance_reduction"],
        },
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
        "private-witness": data / "ranked-gaps/icdar-endorsement-v1.json",
    }.items():
        parser.add_argument("--" + flag, type=Path, default=path)
    for flag in ("readable", "output"):
        parser.add_argument("--" + flag, type=Path, required=True)
    args = parser.parse_args()
    try:
        attestation = verify(args)
        with args.output.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(attestation, indent=2, sort_keys=True) + "\n")
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(2, f"Independent readable-distance verification failed: {error}\n")


if __name__ == "__main__":
    main()
