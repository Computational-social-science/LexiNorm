"""Replay the frozen context-guard comparison on previously exposed cases."""

import argparse
import json
import sys
from dataclasses import asdict
from hashlib import sha256
from importlib.metadata import version
from inspect import getfile
from pathlib import Path

from lexinorm_boundary import CORPUS_SHA, DICT_SHA, QUOTAS, VERSION
from lexinorm_join import _artifact_hash as _file_hash

from spelling_checker import SpellingChecker
from spelling_checker.boundary_context import BoundaryContext

BOUNDARY_RESULT = Path(__file__).with_name("lexinorm-boundary-results.json")
BOUNDARY_SHA256 = "e495483759e440ab54e2f79776bb26986aa7c83615ad08580857330ed5419fa4"
REFERENCE_SHA256 = "dddbe8c30fc7c249448c68b2bc0b82a5f10d1a06018073613bfc40a3db49ea02"
DEVELOPMENT_CORPUS_SHA256 = (
    "3b6affc5bb19cdeae7c037fe3b44082085611f5ebcd847317cb54cf2fadd896c"
)
PROVENANCE_SHA256 = "33f9ea6bf83e6c3816f1800caffbfcac4a8036721b9ede881a8f297192cb4513"
SOURCE_REVISIONS = {
    "django": "fe7b7dc8b47937e6e4e7979a8b2ec1ba0fa122b2",
    "kubernetes": "0458d998eb8dec8fccfdf60f993cf87803504d05",
}
DEPENDENCIES = {"symspellpy": "6.9.0", "editdistpy": "0.1.6"}


def _pinned_json(path, expected, label):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError(f"{label} SHA-256 disagrees with the frozen protocol")
    return json.loads(raw)


def _cases(reference):
    published = _pinned_json(BOUNDARY_RESULT, BOUNDARY_SHA256, "Published result")
    sealed = _pinned_json(reference, REFERENCE_SHA256, "Historical reference")
    cases, records = sealed["cases"], published["records"]
    published_by_id = {record["id"]: record for record in records}
    if (
        sealed["version"] != VERSION
        or sealed["corpus_sha256"] != CORPUS_SHA
        or len(cases) != sum(QUOTAS.values())
        or len(records) != len(cases)
        or len(published_by_id) != len(cases)
        or {case["id"] for case in cases} != set(published_by_id)
    ):
        raise ValueError("Historical reference rows do not match the published result")
    for case in cases:
        published_row = published_by_id[case["id"]]
        if (
            case["kind"] != published_row["kind"]
            or sha256(case["typo"].encode()).hexdigest() != published_row["typo_sha256"]
        ):
            raise ValueError(f"Historical case disagrees with result: {case['id']}")
    return cases, published_by_id


def _primary_cases(records):
    closed = {
        key
        for key, row in records.items()
        if row["candidate"]["clean_changed"] and not row["lightweight"]["clean_changed"]
    }
    split = {
        key
        for key, row in records.items()
        if row["kind"] == "split" and row["candidate"]["typo_exact"]
    }
    if len(closed) != 2 or len(split) != 7:
        raise ValueError(
            "Published primary case counts disagree with the frozen protocol"
        )
    return closed, split


def _correct_pair(engine, case):
    text = {side: engine.correct_text(case[side]) for side in ("typo", "clean")}
    flags = {
        "typo_exact": text["typo"] == case["clean"],
        "clean_changed": text["clean"] != case["clean"],
    }
    return flags, text


def _queries(engine, context, case):
    for side in ("typo", "clean"):
        text = case[side]
        spans = sorted(engine._protected_spans(text))
        for start, (end, replacement) in engine._nonoverlapping_boundary_edits(
            text, spans
        ).items():
            first, separator, second = replacement.partition(" ")
            if separator:
                evidence = context.evidence(text, start, end, first, second)
                yield {
                    "id": case["id"],
                    "side": side,
                    "text": text,
                    "start": start,
                    "end": end,
                    "first": first,
                    "second": second,
                    **asdict(evidence),
                    "veto": evidence.veto,
                }


def _summarize(outputs, queries, closed, split):
    clean_ids = sorted(closed)
    primary = {
        "closed_ids": clean_ids,
        "split_ids": sorted(split),
        "closed_attestation": [],
    }
    for case_id in clean_ids:
        evidence = []
        for query in queries:
            if query["id"] != case_id or query["side"] != "clean":
                continue
            flanks = [query[key] for key in ("left", "right") if query[key] is not None]
            evidence.append(
                {
                    "left_closed_df": (query["left"] or {}).get("closed_df", 0),
                    "left_open_df": (query["left"] or {}).get("open_df", 0),
                    "right_closed_df": (query["right"] or {}).get("closed_df", 0),
                    "right_open_df": (query["right"] or {}).get("open_df", 0),
                    "closed_attested": any(flank["closed_df"] >= 2 for flank in flanks),
                    "open_unattested": all(flank["open_df"] == 0 for flank in flanks),
                    "veto": query["veto"],
                }
            )
        primary["closed_attestation"].append({"id": case_id, "proposals": evidence})

    full, paired = {}, {}
    for arm in ("unique", "candidate"):
        primary[arm] = {
            "preserved_closed": sum(
                not row[arm]["clean_changed"] for row in outputs if row["id"] in closed
            ),
            "retained_split_exact": sum(
                row[arm]["typo_exact"] for row in outputs if row["id"] in split
            ),
        }
        full[arm] = {
            key: sum(row[arm][key] for row in outputs)
            for key in ("typo_exact", "clean_changed")
        }
    for key in ("typo_exact", "clean_changed"):
        paired[key] = {
            "unique_only": sum(
                row["unique"][key] and not row["candidate"][key] for row in outputs
            ),
            "candidate_only": sum(
                row["candidate"][key] and not row["unique"][key] for row in outputs
            ),
        }
    candidate = primary["candidate"]
    passed = (
        candidate["preserved_closed"] >= 1 and candidate["retained_split_exact"] == 7
    )
    return {
        "status": "PASS" if passed else "FAIL",
        "primary": primary,
        "full": full,
        "paired": paired,
    }


def run(args):
    if (
        sys.version_info[:3] != (3, 14, 2)
        or {name: version(name) for name in DEPENDENCIES} != DEPENDENCIES
    ):
        raise ValueError("Use frozen Python 3.14.2 and replay dependency versions")
    if args.corpus_sha256 != DEVELOPMENT_CORPUS_SHA256:
        raise ValueError(
            "The supplied corpus digest differs from the frozen comparison"
        )
    if args.trace is not None and args.trace.exists():
        raise FileExistsError(f"Private trace path already exists: {args.trace}")
    if {name: _file_hash(args.data_dir / name) for name in DICT_SHA} != DICT_SHA:
        raise ValueError("A dictionary SHA-256 disagrees with the frozen protocol")
    context = BoundaryContext(args.context_index)
    index_sha = _file_hash(context.path)
    if context.provenance.corpus_sha256 != args.corpus_sha256:
        raise ValueError("The index corpus SHA-256 disagrees with the frozen input")
    manifest = _pinned_json(
        args.corpus_provenance, PROVENANCE_SHA256, "Corpus manifest"
    )
    if (
        manifest["schema"] != "lexinorm-context-corpus-v1"
        or manifest["corpus"]["sha256"] != args.corpus_sha256
        or manifest["corpus"]["documents"] != context.provenance.input_documents
        or {source["project"]: source["revision"] for source in manifest["sources"]}
        != SOURCE_REVISIONS
    ):
        raise ValueError("Corpus manifest disagrees with the frozen source or index")
    cases, records = _cases(args.reference)
    closed, split = _primary_cases(records)
    flags = {"experimental_join": True, "experimental_split": True}
    unique = SpellingChecker(args.data_dir, split_policy="unique", **flags)
    outputs = []
    for case in cases:
        scores, text = _correct_pair(unique, case)
        outputs.append(
            {
                "id": case["id"],
                "kind": case["kind"],
                "unique": scores,
                "text_outputs": {"unique": text},
            }
        )
    mismatches = [
        row["id"] for row in outputs if row["unique"] != records[row["id"]]["candidate"]
    ]
    if mismatches:
        return {
            "status": "INDETERMINATE",
            "problems": ["Unique arm disagrees with the published replay"],
            "baseline_parity": {"checked": len(outputs), "mismatch_ids": mismatches},
        }
    candidate = SpellingChecker(
        args.data_dir,
        split_policy="context-guard",
        context_index=args.context_index,
        **flags,
    )
    queries = []
    for case, row in zip(cases, outputs, strict=True):
        row["candidate"], row["text_outputs"]["candidate"] = _correct_pair(
            candidate, case
        )
        queries.extend(_queries(unique, context, case))
    if _file_hash(context.path) != index_sha:
        raise ValueError("Context index changed during replay")
    summary = _summarize(outputs, queries, closed, split)
    summary.update(
        baseline_parity={"checked": len(outputs), "mismatch_ids": []},
        independent_attestation="NOT_CHECKED_BY_REPLAY",
        query_count=len(queries),
        vetoes=sum(query["veto"] for query in queries),
        reference_sha256=REFERENCE_SHA256,
        published_sha256=BOUNDARY_SHA256,
        data_sha256=DICT_SHA,
        context_index_sha256=index_sha,
        corpus=asdict(context.provenance),
        corpus_provenance_sha256=PROVENANCE_SHA256,
        source_revisions=SOURCE_REVISIONS,
        engine_sha256={
            Path(path).name: _file_hash(Path(path))
            for path in (getfile(SpellingChecker), getfile(BoundaryContext), __file__)
        },
        python=".".join(map(str, sys.version_info[:3])),
        dependencies=DEPENDENCIES,
    )
    if args.trace is not None:
        trace = {
            "corpus_sha256": args.corpus_sha256,
            "queries": queries,
            "outputs": outputs,
        }
        raw = (json.dumps(trace, sort_keys=True, indent=2) + "\n").encode("utf-8")
        with args.trace.open("xb") as stream:
            stream.write(raw)
        summary["trace_sha256"] = sha256(raw).hexdigest()
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--context-index", type=Path, required=True)
    parser.add_argument("--corpus-sha256", required=True)
    parser.add_argument(
        "--corpus-provenance", type=Path, required=True, help="frozen corpus manifest"
    )
    parser.add_argument(
        "--trace", type=Path, help="private output containing source text"
    )
    args = parser.parse_args()
    try:
        summary = run(args)
    except (OSError, ValueError, KeyError, TypeError) as error:
        summary = {"status": "INDETERMINATE", "problems": [str(error)]}
    print(json.dumps(summary, indent=2, sort_keys=True))
    return {"PASS": 0, "FAIL": 1, "INDETERMINATE": 2}[summary["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
