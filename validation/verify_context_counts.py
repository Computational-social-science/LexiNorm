"""Recount every traced contextual decision directly from the frozen corpus."""

import argparse
import hashlib
import json
import sys
import unicodedata
from pathlib import Path


def constituent(char):
    return char.isalnum() or unicodedata.category(char) in {
        "Mc",
        "Me",
        "Mn",
        "Pc",
        "Cf",
    }


def words_in_runs(text):
    """Group whole lexical atoms before selecting ASCII words for comparison."""
    previous = 0
    run = []
    i = 0
    while i < len(text):
        if not constituent(text[i]):
            i += 1
            continue
        start = i
        i += 1
        while i < len(text):
            if constituent(text[i]):
                i += 1
            elif text[i] in "'’" and i + 1 < len(text) and constituent(text[i + 1]):
                i += 2
            else:
                break
        word = text[start:i]
        if word.isascii() and word.isalpha():
            if run and set(text[previous:start]) - {" ", "\t"}:
                yield run
                run = []
            run.append((word.lower(), start, i))
            previous = i
    if run:
        yield run


def flanks(query):
    text = query["text"]
    start, end = query["start"], query["end"]
    first, second = query["first"].lower(), query["second"].lower()
    if text[start:end].lower() != first + second:
        raise ValueError("The proposed tokens do not reconstruct the input span")
    for run in words_in_runs(text):
        for i, (closed, left, right) in enumerate(run):
            if (left, right) == (start, end):
                result = {}
                if i:
                    anchor = run[i - 1][0]
                    result["left"] = (
                        anchor,
                        f"{anchor} {closed}",
                        f"{anchor} {first} {second}",
                    )
                if i + 1 < len(run):
                    anchor = run[i + 1][0]
                    result["right"] = (
                        anchor,
                        f"{closed} {anchor}",
                        f"{first} {second} {anchor}",
                    )
                return result
    return {}


def verify(corpus, trace_raw, result):
    if hashlib.sha256(trace_raw).hexdigest() != result.get("trace_sha256"):
        raise ValueError("Private trace does not match the replay fingerprint")
    trace = json.loads(trace_raw)
    if not (
        hashlib.sha256(corpus).hexdigest()
        == trace["corpus_sha256"]
        == result["corpus"]["corpus_sha256"]
    ):
        raise ValueError("Corpus does not match the trace")
    queries = trace["queries"]
    if not queries or len(queries) != result.get("query_count"):
        raise ValueError("Missing post-arbitration queries")
    signatures = set()
    ids = set()
    for raw in corpus.splitlines():
        record = json.loads(raw)
        if record["id"] in ids:
            raise ValueError("Repeated input document ID")
        ids.add(record["id"])
        runs = [" ".join(w[0] for w in run) for run in words_in_runs(record["text"])]
        # Padding permits exact substring searches without matching across barriers.
        signatures.add(" " + " \n ".join(runs) + " ")

    contexts = [flanks(query) for query in queries]
    grams = {gram for ctx in contexts for _, c, o in ctx.values() for gram in (c, o)}
    if not grams:
        raise ValueError("No observable contextual counts to compare")
    frequency = {g: sum(f" {g} " in doc for doc in signatures) for g in grams}
    primary = result["primary"]
    closed_cases = {key: [] for key in primary["closed_ids"]}
    lexical_coverage = []
    cells = veto_count = 0
    for number, (query, ctx) in enumerate(zip(queries, contexts), 1):
        closed_support, open_support = [], []
        for side in ("left", "right"):
            observed = query[side]
            if side in ctx:
                anchor, c, o = ctx[side]
                expected = {
                    "anchor": anchor,
                    "closed_df": frequency[c],
                    "open_df": frequency[o],
                }
                closed_support.append(frequency[c])
                open_support.append(frequency[o])
                cells += 2
            else:
                expected = None
            if observed != expected:
                raise ValueError(
                    f"Direct count or anchor differs at query {number} ({side})"
                )
        veto = max(closed_support, default=0) >= 2 and sum(open_support) == 0
        if query["veto"] is not veto:
            raise ValueError(f"Veto differs at query {number}")
        veto_count += veto
        if query["id"] in closed_cases and query["side"] == "clean":
            proposal = {
                "closed_attested": max(closed_support, default=0) >= 2,
                "open_unattested": sum(open_support) == 0,
                "veto": veto,
            }
            for side in ("left", "right"):
                proposal[f"{side}_closed_df"] = (
                    frequency[ctx[side][1]] if side in ctx else 0
                )
                proposal[f"{side}_open_df"] = (
                    frequency[ctx[side][2]] if side in ctx else 0
                )
            closed_cases[query["id"]].append(proposal)
            token = query["text"][query["start"] : query["end"]].lower()
            lexical_coverage.append(
                {
                    "id": query["id"],
                    "closed_token_documents": sum(
                        f" {token} " in doc for doc in signatures
                    ),
                }
            )
    if primary["closed_attestation"] != [
        {"id": key, "proposals": values} for key, values in sorted(closed_cases.items())
    ]:
        raise ValueError("Published primary attestation differs from direct scan")
    return {
        "input_documents": len(ids),
        "unique_documents": len(signatures),
        "queries": len(queries),
        "distinct_ngrams": len(grams),
        "count_cells": cells,
        "vetoed": veto_count,
        "posthoc_closed_token_coverage": lexical_coverage,
    }


def scored_cases(reference_raw, published_raw, trace, result):
    references = json.loads(reference_raw)["cases"]
    previous = {r["id"]: r for r in json.loads(published_raw)["records"]}
    outputs = {row["id"]: row for row in trace["outputs"]}
    case_ids = {r["id"] for r in references}
    closed_ids = sorted(
        k
        for k, r in previous.items()
        if r["candidate"]["clean_changed"] and not r["lightweight"]["clean_changed"]
    )
    split_ids = sorted(
        k
        for k, r in previous.items()
        if r["kind"] == "split" and r["candidate"]["typo_exact"]
    )
    if (
        len(trace["outputs"]) != 72
        or len(case_ids) != 72
        or set(outputs) != case_ids
        or set(previous) != case_ids
        or result["primary"]["closed_ids"] != closed_ids
        or result["primary"]["split_ids"] != split_ids
        or hashlib.sha256(reference_raw).hexdigest() != result["reference_sha256"]
        or hashlib.sha256(published_raw).hexdigest() != result["published_sha256"]
    ):
        raise ValueError("Incomplete or inconsistent historical reference")
    measures = ("typo_exact", "clean_changed")
    full = {arm: dict.fromkeys(measures, 0) for arm in ("unique", "candidate")}
    paired = {m: {"candidate_only": 0, "unique_only": 0} for m in measures}
    primary = {arm: {"preserved_closed": 0, "retained_split_exact": 0} for arm in full}
    for ref in references:
        row = outputs[ref["id"]]
        old = previous[ref["id"]]
        for arm in full:
            strings = row["text_outputs"][arm]
            flags = {
                "typo_exact": strings["typo"] == ref["clean"],
                "clean_changed": strings["clean"] != ref["clean"],
            }
            if flags != row[arm] or (arm == "unique" and flags != old["candidate"]):
                raise ValueError(
                    "Stored exactness or baseline parity disagrees with actual output"
                )
            for m in measures:
                full[arm][m] += flags[m]
            if (
                old["candidate"]["clean_changed"]
                and not old["lightweight"]["clean_changed"]
            ):
                primary[arm]["preserved_closed"] += not flags["clean_changed"]
            if old["kind"] == "split" and old["candidate"]["typo_exact"]:
                primary[arm]["retained_split_exact"] += flags["typo_exact"]
        for m in measures:
            if row["unique"][m] != row["candidate"][m]:
                side = "unique_only" if row["unique"][m] else "candidate_only"
                paired[m][side] += 1
    if (
        full != result["full"]
        or paired != result["paired"]
        or any(primary[k] != result["primary"][k] for k in full)
    ):
        raise ValueError("Aggregate report disagrees with row-wise scoring")
    candidate = primary["candidate"]
    status = (
        "PASS"
        if candidate["preserved_closed"] >= 1 and candidate["retained_split_exact"] == 7
        else "FAIL"
    )
    if status != result["status"]:
        raise ValueError("Incorrect developmental verdict")
    return len(outputs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("corpus", "trace", "result", "reference"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = json.loads(args.result.read_bytes())
        trace_raw = args.trace.read_bytes()
        check = verify(args.corpus.read_bytes(), trace_raw, result)
        if check["vetoed"] != result["vetoes"] or any(
            check[key] != result["corpus"][key]
            for key in ("unique_documents", "input_documents")
        ):
            raise ValueError("Verified corpus or veto totals disagree")
        published = Path(__file__).with_name("lexinorm-boundary-results.json")
        check["scored_cases"] = scored_cases(
            args.reference.read_bytes(),
            published.read_bytes(),
            json.loads(trace_raw),
            result,
        )
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Direct-scan verification failed: {error}\n")
    print(
        json.dumps(
            {
                "version": "lexinorm-context-development-v1",
                "replay": result,
                "verification": check,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
