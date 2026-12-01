"""Audit the software-document comparison without invoking the checker or index."""

import argparse
import hashlib
import json
from pathlib import Path

from verify_context_counts import scored_cases, verify, words_in_runs
from verify_rfc_comparison import (
    HERE,
    HISTORICAL,
    load_bytes,
    proposal_parity,
    scan_windows,
)

PRIOR_REPORT_SHA256_LF = (
    "8df6dd318f4734a4da4eb4685dd3998ddd71bf94a6e00632744c0b133b049e98"
)
PUBLISHED_SHA256 = "e495483759e440ab54e2f79776bb26986aa7c83615ad08580857330ed5419fa4"
SIDES = ("left", "right")
MEASURES = ("typo_exact", "clean_changed")


def lf_digest(raw):
    return hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()


def verify_terms(corpus, queries, primary):
    """Count whole-token support once per distinct sequence of normalized runs."""
    query_tokens = {(q["first"] + q["second"]).lower() for q in queries}
    if any(not word.isascii() or not word.isalpha() for word in query_tokens):
        raise ValueError("A traced split does not produce an ASCII closed token")
    signatures = set()
    for line in corpus.splitlines():
        words = words_in_runs(json.loads(line)["text"])
        signatures.add(tuple(tuple(w[0] for w in run) for run in words))
    counts = dict.fromkeys(sorted(query_tokens), 0)
    for document in signatures:
        present = {word for run in document for word in run}
        for word in query_tokens.intersection(present):
            counts[word] += 1

    rows = []
    for number, q in enumerate(queries, 1):
        closed_df = counts[(q["first"] + q["second"]).lower()]
        term_veto = closed_df >= 2
        if type(q["term_df"]) is not int or q["term_df"] != closed_df:
            raise ValueError(
                f"Closed-token document count differs at proposal {number}"
            )
        if q["term_veto"] is not term_veto:
            raise ValueError(f"Term veto differs at proposal {number}")
        anchors = {side: q[side] for side in SIDES if q[side] is not None}
        if any(flank["closed_df"] > closed_df for flank in anchors.values()) or (
            q["veto"] and not term_veto
        ):
            raise ValueError(
                f"Anchored veto or count exceeds term support at proposal {number}"
            )
        if q["side"] == "clean" and q["id"] in primary["closed_ids"]:
            rows.append(
                {
                    "id": q["id"],
                    "proposal": number,
                    "closed_token_documents": closed_df,
                    "available_anchors": list(anchors),
                    "anchored_closed_documents": {
                        side: flap["closed_df"] for side, flap in anchors.items()
                    },
                    "anchored_open_documents": {
                        side: flap["open_df"] for side, flap in anchors.items()
                    },
                    "term_veto": term_veto,
                    "anchored_veto": q["veto"],
                }
            )
    return {
        "distinct_tokens": len(counts),
        "document_count": len(signatures),
        "vetoed": sum(q["term_veto"] for q in queries),
        "closed_cases": rows,
    }


def projected_term(trace, result):
    """Make a view for the previously verified independent two-arm scorer."""
    term = result["term"]
    rows = []
    for row in trace["outputs"]:
        for arm in ("unique", "candidate", "term"):
            strings = row["text_outputs"][arm]
            flags = row[arm]
            if set(strings) != {"clean", "typo"} or any(
                not isinstance(value, str) for value in strings.values()
            ):
                raise ValueError("Missing actual output text")
            if set(flags) != set(MEASURES) or any(
                type(value) is not bool for value in flags.values()
            ):
                raise ValueError("Invalid case flags")
        rows.append(
            {
                **row,
                "candidate": row["term"],
                "text_outputs": {
                    **row["text_outputs"],
                    "candidate": row["text_outputs"]["term"],
                },
            }
        )
    return {**trace, "outputs": rows}, {
        **result,
        "status": term["status"],
        "primary": {**result["primary"], "candidate": term["primary"]},
        "full": {**result["full"], "candidate": term["full"]},
        "paired": term["paired"],
    }


def flips(outputs, arm):
    result = {}
    for measure in MEASURES:
        result[measure] = {
            "unique_only": sorted(
                row["id"]
                for row in outputs
                if row["unique"][measure] and not row[arm][measure]
            ),
            "candidate_only": sorted(
                row["id"]
                for row in outputs
                if row[arm][measure] and not row["unique"][measure]
            ),
        }
    return result


def verify_output_paths(prior, trace):
    prior_outputs = {
        row["id"]: row["text_outputs"]["unique"] for row in prior["outputs"]
    }
    tripped = {
        arm: {(q["id"], q["side"]) for q in trace["queries"] if q[field]}
        for arm, field in (("candidate", "veto"), ("term", "term_veto"))
    }
    for row in trace["outputs"]:
        outputs = row["text_outputs"]
        if outputs["unique"] != prior_outputs[row["id"]]:
            raise ValueError("Baseline output differs from the first replay")
        for arm, opportunities in tripped.items():
            for side in ("clean", "typo"):
                if (
                    outputs[arm][side] != outputs["unique"][side]
                    and (row["id"], side) not in opportunities
                ):
                    raise ValueError("Output differs without a corresponding veto")


def audit(corpus, reference, published, prior, trace_raw, result, freeze_raw):
    freeze = json.loads(freeze_raw)
    trace = json.loads(trace_raw)
    if (
        trace["freeze_sha256_lf"] != lf_digest(freeze_raw)
        or result["freeze_sha256_lf"] != trace["freeze_sha256_lf"]
        or result["plan_sha256_lf"] != freeze["plan_sha256"]
        or result["corpus_provenance_sha256"] != freeze["corpus_provenance_sha256"]
        or result["context_index_sha256"] != freeze["context_index_sha256"]
        or result["baseline_parity"] != {"checked": 72, "mismatch_ids": []}
    ):
        raise ValueError("Trace, baseline or report differs from the experiment freeze")
    by_id = {case["id"]: case for case in json.loads(reference)["cases"]}
    parity = proposal_parity(by_id, prior, trace)
    if parity != 20 or parity != result["query_count"]:
        raise ValueError("Trace does not cover all 20 registered proposals")

    anchored = verify(corpus, trace_raw, result)
    terms = verify_terms(corpus, trace["queries"], result["primary"])
    if (
        any(
            anchored[key] != freeze[key]
            for key in ("input_documents", "unique_documents")
        )
        or anchored["unique_documents"] != terms["document_count"]
        or anchored["vetoed"] != result["vetoes"]
        or terms["vetoed"] != result["term"]["vetoes"]
    ):
        raise ValueError("Independent corpus totals disagree")

    term_trace, term_result = projected_term(trace, result)
    anchored["scored_cases"] = scored_cases(reference, published, trace, result)
    terms["scored_cases"] = scored_cases(reference, published, term_trace, term_result)
    verify_output_paths(prior, trace)
    split_ids = set(result["primary"]["split_ids"])
    opportunities = [
        q for q in trace["queries"] if q["id"] in split_ids and q["side"] == "typo"
    ]
    return {
        "verification": {
            "anchored": anchored,
            "term": terms,
            "anchored_veto_subset_verified": True,
            "matched_ordered_proposals": parity,
            "paired_case_ids": {
                "anchored": flips(trace["outputs"], "candidate"),
                "term": flips(trace["outputs"], "term"),
            },
        },
        "exact_split_inputs": {
            "cases": len(split_ids),
            "eligible_cases": len({q["id"] for q in opportunities}),
            "eligible_proposals": len(opportunities),
            "vetoed_proposals": {
                "anchored": sum(q["veto"] for q in opportunities),
                "term": sum(q["term_veto"] for q in opportunities),
            },
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    for mode in ("overlap", "verify"):
        command = modes.add_parser(mode)
        for name in ("reference", "corpus", "freeze"):
            command.add_argument("--" + name, type=Path, required=True)
        if mode == "verify":
            for name in ("prior-trace", "trace", "result", "overlap"):
                command.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    try:
        prior_raw = (HERE / "lexinorm-context-development-results.json").read_bytes()
        if lf_digest(prior_raw) != PRIOR_REPORT_SHA256_LF:
            raise ValueError(
                "The previous development report differs from its frozen digest"
            )
        prior = json.loads(prior_raw)["replay"]
        raw_freeze = args.freeze.read_bytes()
        freeze = json.loads(raw_freeze)
        if freeze["schema"] != "lexinorm-software-context-freeze-v1":
            raise ValueError("Unrecognized experiment freeze")
        reference = load_bytes(args.reference, HISTORICAL)
        corpus = load_bytes(args.corpus, freeze["corpus_sha256"])
        primary = prior["primary"]
        overlap = scan_windows(
            json.loads(reference)["cases"],
            corpus,
            primary["closed_ids"] + primary["split_ids"],
        )
        if (
            overlap["windows_checked"] != 144
            or overlap["input_documents"] != freeze["input_documents"]
        ):
            raise ValueError("Overlap denominator disagrees with the experiment freeze")
        report = overlap
        if args.mode == "verify":
            if overlap != json.loads(args.overlap.read_bytes()):
                raise ValueError("Overlap scan differs from pre-scoring record")
            result = json.loads(args.result.read_bytes())
            report = {
                "version": "lexinorm-software-context-development-v1",
                "replay": result,
                "overlap": overlap,
                **audit(
                    corpus,
                    reference,
                    load_bytes(
                        HERE / "lexinorm-boundary-results.json", PUBLISHED_SHA256
                    ),
                    json.loads(load_bytes(args.prior_trace, prior["trace_sha256"])),
                    load_bytes(args.trace, result["trace_sha256"]),
                    result,
                    raw_freeze,
                ),
            }
    except (KeyError, ValueError, TypeError, OSError) as error:
        parser.exit(2, f"Software-document comparison incomplete: {error}\n")
    print(json.dumps(report, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
