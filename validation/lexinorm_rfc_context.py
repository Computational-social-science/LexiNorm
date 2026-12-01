"""Replay the exposed boundary pairs with the separately frozen RFC corpus."""

import argparse
import json
import re
import sys
from dataclasses import asdict
from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
from inspect import getfile
from pathlib import Path

import lexinorm_context_development as previous
from lexinorm_join import _artifact_hash as file_hash

from spelling_checker import SpellingChecker
from spelling_checker.boundary_context import BoundaryContext

FREEZE_SCHEMA = "lexinorm-rfc-context-freeze-v1"
MANIFEST_SCHEMA = "lexinorm-rfc-context-v1"
DIGEST_KEYS = (
    "plan_sha256",
    "corpus_sha256",
    "corpus_provenance_sha256",
    "context_index_sha256",
)
PRIOR_PATH = Path(__file__).with_name("lexinorm-context-development-results.json")
PRIOR_SHA256 = "8df6dd318f4734a4da4eb4685dd3998ddd71bf94a6e00632744c0b133b049e98"
BASELINE_PRIMARY = {"preserved_closed": 0, "retained_split_exact": 7}
BASELINE_FULL = {"typo_exact": 23, "clean_changed": 18}


def lf_bytes(path):
    return path.read_bytes().replace(b"\r\n", b"\n")


def read_freeze(raw):
    freeze = json.loads(raw)
    keys = {*DIGEST_KEYS, "schema", "input_documents", "unique_documents"}
    if not isinstance(freeze, dict) or freeze.keys() != keys:
        raise ValueError("Unexpected RFC freeze fields")
    if freeze["schema"] != FREEZE_SCHEMA or any(
        not isinstance(freeze[key], str)
        or not re.fullmatch(r"[0-9a-f]{64}", freeze[key])
        for key in DIGEST_KEYS
    ):
        raise ValueError("Invalid RFC freeze schema or SHA-256")
    inputs, unique = freeze["input_documents"], freeze["unique_documents"]
    if (
        type(inputs) is not int
        or type(unique) is not int
        or not 1 <= unique <= inputs <= 1000
    ):
        raise ValueError("Invalid RFC freeze document counts")
    return freeze


def frozen_inputs(args):
    freeze_raw = lf_bytes(args.freeze)
    freeze = read_freeze(freeze_raw)
    checks = {
        "plan_sha256": sha256(lf_bytes(args.plan)).hexdigest(),
        "corpus_sha256": file_hash(args.corpus),
        "corpus_provenance_sha256": file_hash(args.corpus_provenance),
        "context_index_sha256": file_hash(args.context_index),
    }
    for key, digest in checks.items():
        if freeze[key] != digest:
            raise ValueError(f"RFC freeze disagrees with {key}")
    manifest = previous._pinned_json(
        args.corpus_provenance, freeze["corpus_provenance_sha256"], "RFC provenance"
    )
    selection = manifest["selection"]
    corpus = manifest["corpus"]
    if (
        manifest["schema"] != MANIFEST_SCHEMA
        or (selection["first"], selection["last"]) != (8000, 8999)
        or corpus["sha256"] != freeze["corpus_sha256"]
        or corpus["documents"] != freeze["input_documents"]
        or corpus["bytes"] != args.corpus.stat().st_size
    ):
        raise ValueError("RFC provenance disagrees with the frozen selection or corpus")
    return freeze, sha256(freeze_raw).hexdigest()


def validate_prior(report, records, closed, split):
    replay = report["replay"]
    primary = replay["primary"]
    if (
        report["version"] != "lexinorm-context-development-v1"
        or replay["published_sha256"] != previous.BOUNDARY_SHA256
        or replay["reference_sha256"] != previous.REFERENCE_SHA256
        or replay["data_sha256"] != previous.DICT_SHA
        or replay["dependencies"] != previous.DEPENDENCIES
        or replay["python"] != "3.14.2"
        or replay["status"] != "FAIL"
        or replay["baseline_parity"] != {"checked": 72, "mismatch_ids": []}
        or len(records) != 72
        or report["verification"]["scored_cases"] != len(records)
        or primary["closed_ids"] != sorted(closed)
        or primary["split_ids"] != sorted(split)
        or primary["unique"] != BASELINE_PRIMARY
        or replay["full"]["unique"] != BASELINE_FULL
        or {
            key: sum(row["candidate"][key] for row in records.values())
            for key in BASELINE_FULL
        }
        != BASELINE_FULL
    ):
        raise ValueError(
            "The earlier verified baseline disagrees with the RFC comparison"
        )


def engine_hashes():
    files = (getfile(SpellingChecker), getfile(BoundaryContext), previous.__file__)
    return {Path(file).name: sha256(lf_bytes(Path(file))).hexdigest() for file in files}


def run(args):
    if args.trace.exists():
        raise FileExistsError(f"Private trace path already exists: {args.trace}")
    if (
        sys.version_info[:3] != (3, 14, 2)
        or {name: version(name) for name in previous.DEPENDENCIES}
        != previous.DEPENDENCIES
    ):
        raise ValueError("Use frozen Python 3.14.2 and replay dependency versions")
    freeze, freeze_sha = frozen_inputs(args)
    prior_raw = lf_bytes(PRIOR_PATH)
    if sha256(prior_raw).hexdigest() != PRIOR_SHA256:
        raise ValueError(
            "The earlier verified report SHA-256 disagrees with the comparison"
        )
    prior = json.loads(prior_raw)
    hashes = engine_hashes()
    if hashes != prior["replay"]["engine_sha256"]:
        raise ValueError(
            "The checker or inherited measurement differs from the prior replay"
        )
    if {
        name: file_hash(args.data_dir / name) for name in previous.DICT_SHA
    } != previous.DICT_SHA:
        raise ValueError("A dictionary SHA-256 disagrees with the frozen protocol")
    context = BoundaryContext(args.context_index)
    corpus = asdict(context.provenance)
    if any(corpus[key] != freeze[key] for key in corpus):
        raise ValueError("RFC index metadata disagrees with the frozen corpus")

    cases, records = previous._cases(args.reference)
    closed, split = previous._primary_cases(records)
    validate_prior(prior, records, closed, split)
    flags = {"experimental_join": True, "experimental_split": True}
    unique = SpellingChecker(args.data_dir, split_policy="unique", **flags)
    outputs = []
    mismatches = []
    for case in cases:
        scores, strings = previous._correct_pair(unique, case)
        if scores != records[case["id"]]["candidate"]:
            mismatches.append(case["id"])
        outputs.append(
            {"id": case["id"], "unique": scores, "text_outputs": {"unique": strings}}
        )
    parity = {"checked": len(outputs), "mismatch_ids": mismatches}
    if mismatches:
        return {
            "status": "INDETERMINATE",
            "problems": ["Unique arm disagrees with the published replay"],
            "baseline_parity": parity,
        }

    candidate = SpellingChecker(
        args.data_dir,
        split_policy="context-guard",
        context_index=args.context_index,
        **flags,
    )
    queries = []
    for case, row in zip(cases, outputs, strict=True):
        row["candidate"], row["text_outputs"]["candidate"] = previous._correct_pair(
            candidate, case
        )
        queries.extend(previous._queries(unique, context, case))
    if len(queries) != prior["replay"]["query_count"]:
        raise ValueError("Structural split query count disagrees with the prior replay")
    if file_hash(context.path) != freeze["context_index_sha256"]:
        raise ValueError("Context index changed during replay")
    summary = previous._summarize(outputs, queries, closed, split)
    if (
        summary["primary"]["unique"] != BASELINE_PRIMARY
        or summary["full"]["unique"] != BASELINE_FULL
    ):
        raise ValueError(
            "Measured baseline counts disagree with the registered comparison"
        )

    trace = {
        "corpus_sha256": freeze["corpus_sha256"],
        "freeze_sha256_lf": freeze_sha,
        "queries": queries,
        "outputs": outputs,
    }
    raw = (json.dumps(trace, sort_keys=True, indent=2) + "\n").encode("utf-8")
    with args.trace.open("xb") as stream:
        stream.write(raw)
    return {
        **summary,
        "study": FREEZE_SCHEMA,
        "baseline_parity": parity,
        "independent_attestation": "NOT_CHECKED_BY_REPLAY",
        "query_count": len(queries),
        "vetoes": sum(query["veto"] for query in queries),
        "reference_sha256": previous.REFERENCE_SHA256,
        "published_sha256": previous.BOUNDARY_SHA256,
        "prior_result_sha256_lf": PRIOR_SHA256,
        "freeze_sha256_lf": freeze_sha,
        "plan_sha256_lf": freeze["plan_sha256"],
        "data_sha256": previous.DICT_SHA,
        "context_index_sha256": freeze["context_index_sha256"],
        "corpus": corpus,
        "corpus_provenance_sha256": freeze["corpus_provenance_sha256"],
        "engine_sha256_lf": hashes,
        "replay_sha256_lf": sha256(lf_bytes(Path(__file__))).hexdigest(),
        "python": "3.14.2",
        "dependencies": previous.DEPENDENCIES,
        "trace_sha256": sha256(raw).hexdigest(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in (
        "freeze",
        "plan",
        "corpus",
        "corpus-provenance",
        "context-index",
        "data-dir",
        "reference",
        "trace",
    ):
        parser.add_argument(f"--{arg}", required=True, type=Path)
    try:
        summary = run(parser.parse_args())
    except (OSError, ValueError, KeyError, TypeError, PackageNotFoundError) as error:
        summary = {"status": "INDETERMINATE", "problems": [str(error)]}
    print(json.dumps(summary, sort_keys=True, indent=2))
    return {"PASS": 0, "FAIL": 1, "INDETERMINATE": 2}[summary["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
