"""Evaluate a frozen, blinded three-model ballot against source-qualified references."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from commit_oracle import atomic_edit, check, sha
from lexinorm_paired import unique_keys

STRATA = ("KEEP", "SPLIT", "MERGE")
ROLES = ("masked_pll", "instruction_a", "instruction_b")
SOURCE_GATES = ("revision", "prose", "history", "tested_push", "terms")
OPTIONS = ("A", "B")
QUOTA = 24


def parse(raw):
    return json.loads(raw, object_pairs_hook=unique_keys)


def fingerprint(value):
    return sha(
        json.dumps(
            value, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode("utf-8")
    )


def is_sha(value):
    return isinstance(value, str) and re.fullmatch("[a-f0-9]{64}", value) is not None


def keyed(rows, key):
    mapping = {row[key]: row for row in rows}
    check(len(mapping) == len(rows), f"Duplicate {key}")
    return mapping


def presentation(case):
    options = case["options"]
    check(set(options) == set(OPTIONS), "Expected two blind options")
    for text in options.values():
        check(isinstance(text, str) and text.strip(), "Empty or invalid option")
    original, historical = (case[name] for name in ("original", "historical"))
    check(original in OPTIONS and historical in OPTIONS, "Invalid source positions")
    if case["stratum"] == "KEEP":
        check(original == historical, "KEEP witness alters the input")
        alternate = next(option for option in OPTIONS if option != historical)
        check(
            atomic_edit(options[historical].encode(), options[alternate].encode())[0]
            == "SPLIT",
            "KEEP must attest the closed form",
        )
    else:
        check(
            atomic_edit(options[original].encode(), options[historical].encode())[0]
            == case["stratum"],
            "Source operation and stratum differ",
        )
    return {"case_id": case["case_id"], "options": {k: options[k] for k in OPTIONS}}


def read_cases(raw):
    manifest = parse(raw)
    check(
        manifest["version"] == "lexinorm-silver-source-v1",
        "Unknown source manifest version",
    )
    cases = keyed(manifest["cases"], "case_id")
    windows = set()
    for case_id, case in cases.items():
        check(
            isinstance(case_id, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,100}", case_id),
            "Invalid case ID",
        )
        check(case["stratum"] in STRATA, "Unknown stratum")
        gates = case["source_gates"]
        receipts = case["source_receipt_sha256"]
        check(
            set(gates) == set(SOURCE_GATES) and set(receipts) == set(SOURCE_GATES),
            "Incomplete source gate inventory",
        )
        for gate in SOURCE_GATES:
            status, receipt = gates[gate], receipts[gate]
            check(
                status in ("PASS", "FAIL", None)
                and (receipt is None if status is None else is_sha(receipt)),
                "Invalid source status or evidence reference",
            )
        presentation(case)
        pair = tuple(sorted(case["options"].values()))
        check(pair not in windows, "Repeated option pair across cases")
        windows.add(pair)
    return cases


def read_panel(raw):
    panel = parse(raw)
    check(panel["version"] == "lexinorm-silver-panel-v1", "Unknown panel version")
    models = keyed(panel["models"], "role")
    check(set(models) == set(ROLES), "Expected three registered roles")
    for model in models.values():
        check(
            isinstance(model["family"], str) and model["family"].strip(),
            "Missing model family",
        )
        for field in (
            "weights_sha256",
            "tokenizer_sha256",
            "runtime_sha256",
            "settings_sha256",
        ):
            check(is_sha(model[field]), f"Invalid {field}")
    check(
        len({model["family"].strip().casefold() for model in models.values()})
        == len(ROLES)
        and len({model["weights_sha256"] for model in models.values()}) == len(ROLES),
        "Panel requires distinct declared families and weights",
    )
    return models


def read_votes(raw, cases, source_digest, panel_digest):
    payload = parse(raw)
    check(
        payload["version"] == "lexinorm-silver-votes-v1"
        and payload["source_sha256"] == source_digest
        and payload["panel_sha256"] == panel_digest,
        "Votes do not bind the frozen source and panel",
    )
    votes = {}
    for row in payload["votes"]:
        case_id, role = row["case_id"], row["role"]
        check(
            role in ROLES and case_id in cases and (case_id, role) not in votes,
            "Unknown case or role, or duplicate vote",
        )
        case = cases[case_id]
        check(
            all(case["source_gates"][k] == "PASS" for k in SOURCE_GATES),
            "Vote on a source-ineligible case",
        )
        check(
            row["presentation_sha256"] == fingerprint(presentation(case))
            and is_sha(row["response_sha256"]),
            "Invalid presentation or response binding",
        )
        check(row["choice"] in (*OPTIONS, "ABSTAIN"), "Unsupported vote")
        votes[case_id, role] = row["choice"]
    return votes


def evaluate(source, panel=None, raw_votes=None):
    cases = read_cases(source)
    check(raw_votes is None or panel is not None, "Votes need a frozen panel")
    if panel is not None:
        read_panel(panel)
    votes = (
        None
        if raw_votes is None
        else read_votes(raw_votes, cases, sha(source), sha(panel))
    )
    stage_names = (
        "complete_panels",
        "panels_with_abstention",
        "unanimous",
        "history_aligned",
    )
    strata = {}
    sealed = []
    for stratum in STRATA:
        counts = Counter()
        selected = [case for case in cases.values() if case["stratum"] == stratum]
        counts["discovered"] = len(selected)
        for case in selected:
            gates = case["source_gates"]
            for name in SOURCE_GATES:
                counts[f"{name}_missing"] += gates[name] is None
            for gate, label in (
                ("prose", "parsed_source"),
                ("history", "qualified_history"),
                ("tested_push", "exact_push_test"),
                ("terms", "eligible_source"),
            ):
                if gates["revision"] != "PASS" or gates[gate] != "PASS":
                    break
                counts[label] += 1
            else:
                if votes is None:
                    continue
                choices = [votes.get((case["case_id"], role)) for role in ROLES]
                if None in choices:
                    continue
                counts["complete_panels"] += 1
                if "ABSTAIN" in choices:
                    counts["panels_with_abstention"] += 1
                    continue
                if len(set(choices)) == 1:
                    counts["unanimous"] += 1
                    if choices[0] == case["historical"]:
                        counts["history_aligned"] += 1
                        if counts["history_aligned"] <= QUOTA:
                            sealed.append(
                                {
                                    "case_id": case["case_id"],
                                    "stratum": stratum,
                                    "choice": choices[0],
                                }
                            )
        always = (
            "discovered",
            "parsed_source",
            "qualified_history",
            "exact_push_test",
            "eligible_source",
        )
        strata[stratum] = {
            name: counts[name]
            for name in (*always, *(f"{g}_missing" for g in SOURCE_GATES))
        }
        strata[stratum].update(
            {name: None if votes is None else counts[name] for name in stage_names}
        )
        strata[stratum]["consensus_eligible"] = (
            None if votes is None else min(QUOTA, counts["history_aligned"])
        )
    return {
        "status": (
            "INDETERMINATE"
            if len(sealed) != QUOTA * len(STRATA)
            else "SILVER_QUOTA_MET"
        ),
        "quota_per_stratum": QUOTA,
        "source_sha256": sha(source),
        "panel_sha256": None if panel is None else sha(panel),
        "votes_sha256": None if raw_votes is None else sha(raw_votes),
        "strata": strata,
    }, sealed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument(
        "--present",
        action="store_true",
        help="Emit only eligible cases and blind options",
    )
    inputs.add_argument("--votes", type=Path)
    parser.add_argument("--panel", type=Path)
    parser.add_argument("--private-receipt", type=Path)
    args = parser.parse_args()
    try:
        source = args.source.read_bytes()
        if args.present:
            print(
                json.dumps(
                    [
                        presentation(case)
                        for case in read_cases(source).values()
                        if all(case["source_gates"][k] == "PASS" for k in SOURCE_GATES)
                    ],
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0
        summary, eligible = evaluate(
            source,
            args.panel.read_bytes() if args.panel else None,
            args.votes.read_bytes() if args.votes else None,
        )
        if args.private_receipt is not None:
            with args.private_receipt.open("x", encoding="utf-8") as output:
                json.dump(
                    {"summary": summary, "eligible": eligible},
                    output,
                    ensure_ascii=False,
                    indent=2,
                )
        print(json.dumps(summary, indent=2))
        return 0 if summary["status"] == "SILVER_QUOTA_MET" else 2
    except (OSError, KeyError, TypeError, ValueError, AttributeError) as exc:
        parser.exit(1, f"Invalid silver evidence: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
