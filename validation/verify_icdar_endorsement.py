"""Recount ICDAR endorsement from the fixed source bytes and coordinate witness."""

import argparse
import binascii
import json
import re
from collections import Counter
from hashlib import sha256
from pathlib import Path
from string import ascii_letters

LISTING_SHA = "e6136246ad2afaebd9a9ba295265780481e25ff0bcb5602b38ffc6c7a890a5b6"
CORPUS_SHA = "db389a911b011aa82fb194352965226a14548310c1a028f6041b1619c7f2dc65"
PRIOR_SHA = "f89acdf1fc5716cc07df5008cf8b1ecb60243542064e3e97fe677e6e9265f161"
RFC_INDEX_SHA = "701ae6afa7c1c577fc4cdf30e6015225b7d7ee2809ee43f6ad6f6989518e2efe"
PREFIX = "evaluation_4M_without_Finnish/EN/EN1/"
DIRECTIONS = ("insert_space", "delete_space")
BASE = ("gaps", "scorable", "excluded", "initial_errors")
PAIRED = ("gains", "losses", "unscorable_edits")
METRICS = (*BASE, "edits", *PAIRED)
CONTROLS = ("local", "allocation")
FIELDS = re.compile(
    r"\[OCR_toInput\]([^\n]*)\n\[OCR_aligned\]([^\n]*)\n"
    r"\[(?: )?GS_aligned\]([^\n]*)\n?"
)


def insist(condition, message):
    if not condition:
        raise ValueError(message)


def digest(raw):
    return sha256(raw).hexdigest()


def gap_reference(raw):
    text = raw.decode("utf-8-sig").replace("\r\n", "\n")
    parsed = FIELDS.fullmatch(text)
    insist(parsed is not None, "Invalid alignment fields")
    source, observed, reference = parsed.groups()
    insist(
        len(observed) == len(reference)
        and "@" not in source
        and observed.replace("@", "") == source,
        "Alignment does not recover the literal source",
    )
    columns = [i for i, value in enumerate(observed) if value != "@"]
    gaps = {}
    for offset in range(1, len(source)):
        present = source[offset] == " "
        successor = offset + int(present)
        if (
            successor == len(source)
            or source[offset - 1] not in ascii_letters
            or source[successor] not in ascii_letters
        ):
            continue
        lo, hi = columns[offset - 1], columns[successor]
        inner = reference[lo + 1 : hi].replace("@", "")
        desired = None
        if reference[lo] == source[offset - 1] and reference[hi] == source[successor]:
            if inner in ("", " "):
                desired = bool(inner)
        gaps[offset, present] = desired
    return source, gaps


def validate_coordinates(coordinates, gaps):
    insist(
        all(
            isinstance(edge, list)
            and len(edge) == 2
            and type(edge[0]) is int
            and type(edge[1]) is bool
            for edge in coordinates
        ),
        "Invalid coordinate types or arity",
    )
    actual = list(map(tuple, coordinates))
    insist(
        actual == sorted(set(actual)) and set(actual) <= gaps.keys(),
        "Unordered, duplicate, or stale coordinate",
    )
    return set(actual)


def recount(gaps, edits):
    result = {name: Counter(dict.fromkeys(METRICS, 0)) for name in DIRECTIONS}
    old = Counter()
    surviving = Counter()
    for edge, desired in gaps.items():
        present = edge[1]
        direction = DIRECTIONS[present]
        row = result[direction]
        applied = edge in edits
        row["gaps"] += 1
        row["edits"] += applied
        if desired is None:
            row["excluded"] += 1
            row["unscorable_edits"] += applied
        else:
            row["scorable"] += 1
            if desired != present:
                old[direction] += 1
                row["gains"] += applied
            else:
                row["losses"] += applied
            surviving[direction] += desired != (present ^ applied)
    for direction, row in result.items():
        row["initial_errors"] = old[direction]
        insist(
            surviving[direction] == old[direction] - row["gains"] + row["losses"]
            and row["edits"] == sum(row[key] for key in PAIRED)
            and row["gaps"] == row["scorable"] + row["excluded"],
            "Independent error-state identity does not balance",
        )
    return result


def difference(gaps, left, right):
    return {
        name: {key: row[key] for key in PAIRED}
        for name, row in recount(gaps, left - right).items()
    }


def scored_member(gaps, choices):
    insist(
        set(choices)
        in (
            {"copy", "unrestricted", "rfc"},
            {"copy", "unrestricted", "rfc", *CONTROLS},
        ),
        "Missing or additional policy arms",
    )
    edits = {name: validate_coordinates(edits, gaps) for name, edits in choices.items()}
    insist(
        not edits["copy"]
        and all(group <= edits["unrestricted"] for group in edits.values()),
        "Copy arm edited or arm used a position outside the frozen pool",
    )
    return {
        "arms": {name: recount(gaps, selected) for name, selected in edits.items()},
        "paired_against_controls": {
            name: {
                "only_rfc": difference(gaps, edits["rfc"], selected),
                "only_control": difference(gaps, selected, edits["rfc"]),
            }
            for name, selected in edits.items()
            if name in CONTROLS
        },
    }


def net(counts):
    return sum(row["gains"] - row["losses"] for row in counts.values())


def sign(counts):
    value = net(counts)
    return "positive" if value > 0 else "negative" if value < 0 else "tied"


def pooled(members, prior):
    names = members[0]["arms"].keys()
    insist(
        all(member["arms"].keys() == names for member in members),
        "Different arm rosters",
    )
    totals = {}
    states = {}
    for name in names:
        by_member = [member["arms"][name] for member in members]
        totals[name] = {
            direction: {
                key: sum(x[direction][key] for x in by_member) for key in METRICS
            }
            for direction in DIRECTIONS
        }
        states[name] = Counter(map(sign, by_member))
        for label in ("positive", "negative", "tied"):
            states[name].setdefault(label, 0)
    insist(
        totals["unrestricted"] == prior["eligible_subset_totals"],
        "Prior pooled counts differ",
    )
    rfc = totals["rfc"]
    budget = sum(row["edits"] for row in rfc.values())
    controls = [name for name in CONTROLS if name in names]
    insist(
        len(controls) == (2 if budget else 0)
        and all(
            sum(row["edits"] for row in totals[name].values()) == budget
            for name in controls
        ),
        "Matched positive issuance differs",
    )
    pairs = {
        name: {
            side: {
                direction: {
                    key: sum(
                        member["paired_against_controls"][name][side][direction][key]
                        for member in members
                    )
                    for key in PAIRED
                }
                for direction in DIRECTIONS
            }
            for side in ("only_rfc", "only_control")
        }
        for name in controls
    }
    sensitivity = {}
    for name, sides in pairs.items():
        for direction in DIRECTIONS:
            insist(
                all(
                    rfc[direction][key] - totals[name][direction][key]
                    == sides["only_rfc"][direction][key]
                    - sides["only_control"][direction][key]
                    for key in PAIRED
                ),
                "Paired coordinate differences do not recover pooled arm contrast",
            )
        uncertain = sum(
            row["unscorable_edits"]
            for directions in sides.values()
            for row in directions.values()
        )
        contrast = net(rfc) - net(totals[name])
        sensitivity[name] = [contrast - uncertain, contrast + uncertain]
    criteria = {
        "positive_rfc_issuance": budget > 0,
        "repairs_both_directions": all(row["gains"] > 0 for row in rfc.values()),
        "strict_net_gain_vs_copy": net(rfc) > 0,
        **{
            f"greater_net_than_{name}": (
                net(rfc) > net(totals[name]) if name in names else None
            )
            for name in CONTROLS
        },
    }
    details = {}
    for name, by_direction in totals.items():
        rows = {}
        for direction, counts in by_direction.items():
            g, losses, unknown = (counts[key] for key in PAIRED)
            signed = g - losses
            rows[direction] = {
                **counts,
                "scorable_issued": g + losses,
                "conditional_precision": g / (g + losses) if g + losses else None,
                "net": signed,
                "surviving_errors": counts["initial_errors"] - signed,
                "sensitivity_net": [signed - unknown, signed + unknown],
            }
        details[name] = {"directions": rows, "member_outcomes": states[name]}
    return {
        "rfc_issuance": budget,
        "arms": details,
        "paired_against_controls": pairs,
        "criteria": criteria,
        "status": (
            "INDETERMINATE"
            if not budget
            else "PASS" if all(criteria.values()) else "FAIL"
        ),
    }, sensitivity


def verify(args):
    listing_raw = args.listing.read_bytes()
    prior_raw = args.previous.read_bytes().replace(b"\r\n", b"\n")
    report_raw = args.report.read_bytes().replace(b"\r\n", b"\n")
    witness_raw = args.private_witness.read_bytes()
    insist(
        digest(listing_raw) == LISTING_SHA
        and digest(prior_raw) == PRIOR_SHA
        and digest(args.rfc_index.read_bytes()) == RFC_INDEX_SHA,
        "Frozen listing, prior report or index differs",
    )
    listing, prior, report, witness = map(
        json.loads, (listing_raw, prior_raw, report_raw, witness_raw)
    )
    bindings = {
        "prior_report_sha256_lf": PRIOR_SHA,
        "listing_sha256": LISTING_SHA,
        "corpus_sha256": CORPUS_SHA,
        "rfc_index_sha256": RFC_INDEX_SHA,
    }
    paths = [row["path"] for row in listing]
    insist(
        len(paths) == 48
        and paths == sorted(set(paths))
        and all(
            path.startswith(PREFIX)
            and ".." not in path.split("/")
            and path.endswith(".txt")
            for path in paths
        )
        and sum(row["bytes"] for row in listing) == 198684
        and report["version"] == witness["version"] == 1
        and witness["bindings"] == report["bindings"] == bindings
        and report["private_witness_sha256"] == digest(witness_raw)
        and prior["listing_sha256"] == LISTING_SHA
        and prior["corpus_sha256"] == CORPUS_SHA
        and prior["scored_members"] == prior["verified_members"] == 48
        and all(
            [record["path"] for record in container["members"]] == paths
            for container in (prior, report, witness)
        ),
        "Scope or witness provenance mismatch",
    )
    prior_witness = None
    if args.prior_witness.is_file():
        prior_witness_raw = args.prior_witness.read_bytes()
        insist(
            digest(prior_witness_raw) == prior["trace_sha256"],
            "Previous private trace differs",
        )
        prior_witness = json.loads(prior_witness_raw)
        insist(
            [row["path"] for row in prior_witness["members"]] == paths,
            "Previous private roster differs",
        )
    members = []
    allocation_by_pool_size = {name: Counter() for name in ("rfc", "allocation")}
    for index, (record, saved, old) in enumerate(
        zip(listing, witness["members"], prior["members"], strict=True)
    ):
        raw = (args.data_root / record["path"]).read_bytes()
        insist(
            len(raw) == record["bytes"]
            and f"{binascii.crc32(raw):08x}" == record["crc32"]
            and digest(raw) == saved["member_sha256"],
            "Reserved member integrity mismatch",
        )
        source, gaps = gap_reference(raw)
        insist(
            digest(source.encode()) == saved["ocr_sha256"], "Literal OCR hash differs"
        )
        choices = saved["choices"]
        single = len(choices["unrestricted"]) == 1
        for name, allocations in allocation_by_pool_size.items():
            allocations[single] += len(choices.get(name, []))
        if prior_witness is not None:
            trace = prior_witness["members"][index]
            insist(
                trace["member_sha256"] == saved["member_sha256"]
                and trace["ocr_sha256"] == saved["ocr_sha256"]
                and [offset for offset, _ in choices["unrestricted"]]
                == trace["applied_offsets"],
                "Prior unrestricted coordinate identities differ",
            )
        row = {"path": record["path"], **scored_member(gaps, choices)}
        unrestricted = row["arms"]["unrestricted"]
        insist(
            old
            == {
                "path": row["path"],
                "status": "scored",
                "counts": unrestricted,
                "net": sign(unrestricted),
            }
            and row == report["members"][index],
            "Per-member independent recount differs",
        )
        members.append(row)
    outcome, sensitivity = pooled(members, prior)
    insist(
        allocation_by_pool_size["rfc"] == allocation_by_pool_size["allocation"]
        and tuple(
            sum(row[key] for row in prior["eligible_subset_totals"].values())
            for key in ("gaps", "scorable", "initial_errors")
        )
        == (44550, 35261, 129),
        "Frozen coverage or allocation stratum quota differs",
    )
    insist(
        all(report[key] == value for key, value in outcome.items()),
        "Pooled comparison differs",
    )
    return {
        "version": 1,
        "checked_members": len(members),
        "report_sha256_lf": digest(report_raw),
        "private_witness_sha256": digest(witness_raw),
        "prior_coordinate_witness_checked": prior_witness is not None,
        "conditional_status": outcome["status"],
        "paired_full_net_sensitivity": sensitivity,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    validation = Path(__file__).resolve().parent
    data = validation.parent / ".local-data"
    source = data / "icdar-2019-intake"
    for flag, path in {
        "data-root": source,
        "listing": source / "english-members.json",
        "previous": validation / "lexinorm-icdar-ranked-gaps.json",
        "prior-witness": data / "ranked-gaps/icdar.json",
        "rfc-index": data / "rfc-context/context.sqlite3",
    }.items():
        parser.add_argument("--" + flag, type=Path, default=path)
    for flag in ("report", "private-witness", "output"):
        parser.add_argument("--" + flag, type=Path, required=True)
    args = parser.parse_args()
    try:
        result = verify(args)
        with args.output.open("x", encoding="utf-8", newline="\n") as output:
            output.write(json.dumps(result, indent=2, sort_keys=True) + "\n")
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(2, f"Independent ICDAR recount failed: {error}\n")


if __name__ == "__main__":
    main()
