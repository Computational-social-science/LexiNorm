"""Compare whole-token and neighbor evidence with the frozen unique-cut baseline."""

import argparse
import json
import re
import sys
from collections import Counter
from dataclasses import asdict
from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import lexinorm_context_development as historical
import lexinorm_rfc_context as rfc
from lexinorm_join import _artifact_hash as file_hash

from spelling_checker import SpellingChecker
from spelling_checker.boundary_context import (
    BoundaryContext,
    BoundaryProvenance,
    _read_document,
    _word_runs,
)

FREEZE_SCHEMA = "lexinorm-software-context-freeze-v1"
MANIFEST_SCHEMA = "lexinorm-software-context-v1"
FLAGS = {"experimental_join": True, "experimental_split": True}


def term_frequencies(corpus):
    """Count each ASCII term once per distinct sequence of normalized runs."""
    source_digest = sha256()
    documents = set()
    signatures = set()
    counts = Counter()
    with corpus.open("rb") as source:
        for number, line in enumerate(source, 1):
            source_digest.update(line)
            doc_id, text = _read_document(line, number)
            if doc_id in documents:
                raise ValueError(f"Duplicate corpus document on line {number}")
            documents.add(doc_id)
            signature = sha256()
            words = set()
            for run in _word_runs(text):
                signature.update((" ".join(run) + "\n").encode("ascii"))
                words.update(run)
            if signature.digest() not in signatures:
                signatures.add(signature.digest())
                counts.update(words)
    return counts, BoundaryProvenance(
        source_digest.hexdigest(), len(documents), len(signatures)
    )


class TermGuardChecker(SpellingChecker):
    """Veto an already-arbitrated split using exact closed-word support alone."""

    def __init__(self, data_dir, counts):
        super().__init__(data_dir, split_policy="unique", **FLAGS)
        self._term_counts = counts

    def _allows_boundary_edit(self, text, start, end, replacement):
        if " " not in replacement:
            return super()._allows_boundary_edit(text, start, end, replacement)
        return self._term_counts[text[start:end].lower()] < 2


def checker_arms(data_dir, corpus, context_index):
    """Build the three arms from a common verified corpus and return their evidence."""
    context = BoundaryContext(context_index)
    counts, provenance = term_frequencies(corpus)
    if provenance != context.provenance:
        raise ValueError("Term source disagrees with the anchored index metadata")
    engines = {
        "unique": SpellingChecker(data_dir, split_policy="unique", **FLAGS),
        "candidate": SpellingChecker(
            data_dir, split_policy="context-guard", context_index=context_index, **FLAGS
        ),
        "term": TermGuardChecker(data_dir, counts),
    }
    return engines, context, counts


def frozen_inputs(args):
    freeze_raw = rfc.lf_bytes(args.freeze)
    freeze = json.loads(freeze_raw)
    hashes = {
        "plan_sha256": sha256(rfc.lf_bytes(args.plan)).hexdigest(),
        "corpus_sha256": file_hash(args.corpus),
        "corpus_provenance_sha256": file_hash(args.corpus_provenance),
        "context_index_sha256": file_hash(args.context_index),
    }
    keys = {*hashes, "schema", "input_documents", "unique_documents"}
    if not isinstance(freeze, dict) or freeze.keys() != keys:
        raise ValueError("Unexpected software-context freeze fields")
    inputs, unique = freeze["input_documents"], freeze["unique_documents"]
    if (
        freeze["schema"] != FREEZE_SCHEMA
        or type(inputs) is not int
        or type(unique) is not int
        or not 1 <= unique <= inputs
        or any(
            not isinstance(freeze[key], str)
            or not re.fullmatch(r"[0-9a-f]{64}", freeze[key])
            for key in hashes
        )
    ):
        raise ValueError("Invalid software-context freeze schema, counts or SHA-256")
    for key, actual in hashes.items():
        if freeze[key] != actual:
            raise ValueError(f"Freeze disagrees with {key}")
    manifest = historical._pinned_json(
        args.corpus_provenance, freeze["corpus_provenance_sha256"], "Software corpus"
    )
    record = manifest["corpus"]
    if (
        manifest["schema"] != MANIFEST_SCHEMA
        or record["sha256"] != freeze["corpus_sha256"]
        or record["documents"] != inputs
        or record["bytes"] != args.corpus.stat().st_size
    ):
        raise ValueError("Corpus provenance disagrees with frozen corpus")
    return freeze, sha256(freeze_raw).hexdigest()


def validate_environment(data_dir):
    """Check historical runtime, dictionaries and unchanged checker sources."""
    if (
        sys.version_info[:3] != (3, 14, 2)
        or {name: version(name) for name in historical.DEPENDENCIES}
        != historical.DEPENDENCIES
    ):
        raise ValueError("Use frozen Python 3.14.2 and replay dependency versions")
    prior_raw = rfc.lf_bytes(rfc.PRIOR_PATH)
    if sha256(prior_raw).hexdigest() != rfc.PRIOR_SHA256:
        raise ValueError("Earlier verified report SHA-256 disagrees with the plan")
    prior = json.loads(prior_raw)
    hashes = rfc.engine_hashes()
    if hashes != prior["replay"]["engine_sha256"]:
        raise ValueError("The checker or inherited measurement differs from the prior")
    if {
        name: file_hash(data_dir / name) for name in historical.DICT_SHA
    } != historical.DICT_SHA:
        raise ValueError("A dictionary SHA-256 disagrees with the frozen protocol")
    return prior, hashes


def term_summary(outputs, queries, closed, split):
    # Apply the same finite gate and paired scoring used for the anchored arm.
    projected = [{**row, "candidate": row["term"]} for row in outputs]
    scored = historical._summarize(projected, [], closed, split)
    return {
        "status": scored["status"],
        "primary": scored["primary"]["candidate"],
        "full": scored["full"]["candidate"],
        "paired": scored["paired"],
        "vetoes": sum(query["term_veto"] for query in queries),
    }


def run(args):
    if args.trace.exists():
        raise FileExistsError(f"Private trace path already exists: {args.trace}")
    freeze, freeze_sha = frozen_inputs(args)
    prior, hashes = validate_environment(args.data_dir)
    cases, records = historical._cases(args.reference)
    closed, split = historical._primary_cases(records)
    rfc.validate_prior(prior, records, closed, split)
    engines, context, counts = checker_arms(
        args.data_dir, args.corpus, args.context_index
    )
    corpus = asdict(context.provenance)
    if any(corpus[key] != freeze[key] for key in corpus):
        raise ValueError("Software index metadata disagrees with the frozen corpus")

    outputs = []
    queries = []
    for case in cases:
        scores, strings = historical._correct_pair(engines["unique"], case)
        if scores != records[case["id"]]["candidate"]:
            raise ValueError(f"Unique arm disagrees with historical case {case['id']}")
        outputs.append(
            {"id": case["id"], "unique": scores, "text_outputs": {"unique": strings}}
        )
    for case, row in zip(cases, outputs, strict=True):
        for arm in ("candidate", "term"):
            row[arm], row["text_outputs"][arm] = historical._correct_pair(
                engines[arm], case
            )
        for query in historical._queries(engines["unique"], context, case):
            token = query["text"][query["start"] : query["end"]].lower()
            support = counts[token]
            if query["veto"] and support < 2:
                raise ValueError("Anchored veto exceeds whole-token support")
            queries.append({**query, "term_df": support, "term_veto": support >= 2})
    if len(queries) != prior["replay"]["query_count"]:
        raise ValueError("Structural proposal count disagrees with the prior replay")
    if file_hash(context.path) != freeze["context_index_sha256"]:
        raise ValueError("Context index changed during replay")
    anchored = historical._summarize(outputs, queries, closed, split)
    term = term_summary(outputs, queries, closed, split)
    if (
        anchored["primary"]["unique"] != rfc.BASELINE_PRIMARY
        or anchored["full"]["unique"] != rfc.BASELINE_FULL
    ):
        raise ValueError("Measured baseline counts disagree with the plan")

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
        **anchored,
        "term": term,
        "study": FREEZE_SCHEMA,
        "baseline_parity": {"checked": len(outputs), "mismatch_ids": []},
        "independent_attestation": "NOT_CHECKED_BY_REPLAY",
        "query_count": len(queries),
        "vetoes": sum(query["veto"] for query in queries),
        "reference_sha256": historical.REFERENCE_SHA256,
        "published_sha256": historical.BOUNDARY_SHA256,
        "prior_result_sha256_lf": rfc.PRIOR_SHA256,
        "freeze_sha256_lf": freeze_sha,
        "plan_sha256_lf": freeze["plan_sha256"],
        "data_sha256": historical.DICT_SHA,
        "context_index_sha256": freeze["context_index_sha256"],
        "corpus": corpus,
        "corpus_provenance_sha256": freeze["corpus_provenance_sha256"],
        "engine_sha256_lf": hashes,
        "replay_sha256_lf": sha256(rfc.lf_bytes(Path(__file__))).hexdigest(),
        "python": "3.14.2",
        "dependencies": historical.DEPENDENCIES,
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
    if summary["status"] == "INDETERMINATE":
        return 2
    return int(summary["status"] == summary["term"]["status"] == "FAIL")


if __name__ == "__main__":
    raise SystemExit(main())
