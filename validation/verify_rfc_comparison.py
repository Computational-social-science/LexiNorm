"""Check full-window reuse before scoring and reconstruct the corpus contrast after scoring."""

import argparse
import hashlib
import json
import re
from pathlib import Path

from verify_context_counts import verify, scored_cases

HERE = Path(__file__).resolve().parent
HISTORICAL = "dddbe8c30fc7c249448c68b2bc0b82a5f10d1a06018073613bfc40a3db49ea02"
FIELDS = ("id", "side", "text", "start", "end", "first", "second")
WORDS = re.compile(r"[A-Za-z]+")


def load_bytes(path, expected):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError(f"Unexpected SHA-256 for {path.name}")
    return raw


def normalized(text):
    return " ".join(WORDS.findall(text)).lower()


def scan_windows(cases, corpus, primary_ids):
    needles = {}
    for case in cases:
        for side in ("clean", "typo"):
            query = normalized(case[side])
            if not query:
                raise ValueError("Historical input has no ASCII letter run")
            needles[case["id"], side] = " " + query + " "
    hits = {key: [] for key in needles}
    documents = set()
    for line in corpus.splitlines():
        row = json.loads(line)
        if row["id"] in documents:
            raise ValueError("Duplicate document ID")
        documents.add(row["id"])
        haystack = " " + normalized(row["text"]) + " "
        for key, needle in needles.items():
            if needle in haystack:
                hits[key].append(row["id"])
    matched = [
        {
            "id": key[0],
            "side": key[1],
            "words": needles[key].count(" ") - 1,
            "documents": sorted(docs),
        }
        for key, docs in sorted(hits.items())
        if docs
    ]
    return {
        "windows_checked": len(needles),
        "input_documents": len(documents),
        "matched_cases": len({row["id"] for row in matched}),
        "matched_documents": len({doc for row in matched for doc in row["documents"]}),
        "matched_sides": matched,
        "primary_possible_quotation_ids": sorted(
            {r["id"] for r in matched if r["id"] in primary_ids and r["words"] >= 8}
        ),
    }


def proposal_parity(reference, prior, current):
    projections = []
    for trace in (prior, current):
        rows = []
        for q in trace["queries"]:
            if (
                q["side"] not in ("typo", "clean")
                or q["text"] != reference[q["id"]][q["side"]]
            ):
                raise ValueError("Proposal does not match the historical input side")
            if (
                q["text"][q["start"] : q["end"]].lower()
                != (q["first"] + q["second"]).lower()
            ):
                raise ValueError("Proposal does not reconstruct its input span")
            rows.append(tuple(q[key] for key in FIELDS))
        projections.append(rows)
    if projections[0] != projections[1]:
        raise ValueError("Cross-corpus proposal identities disagree")
    return len(projections[0])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("overlap", "verify"):
        p = sub.add_parser(name)
        for field in ("reference", "corpus", "freeze"):
            p.add_argument("--" + field, required=True, type=Path)
        if name == "verify":
            for field in ("prior-trace", "trace", "result", "overlap"):
                p.add_argument("--" + field, required=True, type=Path)
    args = parser.parse_args()
    try:
        prior = json.loads(
            (HERE / "lexinorm-context-development-results.json").read_bytes()
        )["replay"]
        reference = load_bytes(args.reference, HISTORICAL)
        cases = json.loads(reference)["cases"]
        freeze_raw = args.freeze.read_bytes().replace(b"\r\n", b"\n")
        freeze = json.loads(freeze_raw)
        corpus = load_bytes(args.corpus, freeze["corpus_sha256"])
        overlap = scan_windows(
            cases,
            corpus,
            prior["primary"]["closed_ids"] + prior["primary"]["split_ids"],
        )
        if (
            overlap["windows_checked"] != 144
            or overlap["input_documents"] != freeze["input_documents"]
        ):
            raise ValueError("Overlap denominator disagrees with registration")
        if args.command == "overlap":
            report = overlap
        else:
            if overlap != json.loads(args.overlap.read_bytes()):
                raise ValueError("Overlap screen differs from pre-scoring record")
            result = json.loads(args.result.read_bytes())
            if result["context_index_sha256"] != freeze["context_index_sha256"]:
                raise ValueError("Index differs from freeze")
            current_raw = load_bytes(args.trace, result["trace_sha256"])
            current = json.loads(current_raw)
            if (
                current["freeze_sha256_lf"] != hashlib.sha256(freeze_raw).hexdigest()
                or result["freeze_sha256_lf"] != current["freeze_sha256_lf"]
                or result["plan_sha256_lf"] != freeze["plan_sha256"]
                or result["corpus_provenance_sha256"]
                != freeze["corpus_provenance_sha256"]
                or result["baseline_parity"] != {"checked": 72, "mismatch_ids": []}
            ):
                raise ValueError(
                    "Trace, baseline or report differs from the RFC freeze"
                )
            old = json.loads(load_bytes(args.prior_trace, prior["trace_sha256"]))
            by_id = {case["id"]: case for case in cases}
            parity = proposal_parity(by_id, old, current)
            if parity != prior["query_count"] or parity != result["query_count"]:
                raise ValueError("Trace does not cover the frozen proposal set")
            counts = verify(corpus, current_raw, result)
            if (
                counts["vetoed"] != result["vetoes"]
                or counts["unique_documents"] != freeze["unique_documents"]
            ):
                raise ValueError("Independent corpus totals disagree")
            counts["scored_cases"] = scored_cases(
                reference,
                (HERE / "lexinorm-boundary-results.json").read_bytes(),
                current,
                result,
            )
            split_ids = set(prior["primary"]["split_ids"])
            opportunities = [
                q
                for q in current["queries"]
                if q["id"] in split_ids and q["side"] == "typo"
            ]
            report = {
                "version": "lexinorm-rfc-context-development-v1",
                "replay": result,
                "verification": counts,
                "overlap": overlap,
                "matched_ordered_proposals": parity,
                "exact_split_inputs": {
                    "cases": len(split_ids),
                    "eligible_cases": len({q["id"] for q in opportunities}),
                    "eligible_proposals": len(opportunities),
                    "vetoed_proposals": sum(q["veto"] for q in opportunities),
                },
            }
    except (KeyError, ValueError, TypeError, OSError) as error:
        parser.exit(2, f"RFC comparison incomplete: {error}\n")
    print(json.dumps(report, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
