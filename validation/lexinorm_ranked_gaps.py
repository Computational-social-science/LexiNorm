"""Freeze reference-blind ranked-gap outputs on reserved ACL development rows."""

import argparse
import hashlib
import json
from collections.abc import Callable, Iterable
from io import BytesIO
from pathlib import Path

import lexinorm_acl_assessment as acl
from lexinorm_software_context import FLAGS, validate_environment

from spelling_checker.boundary_context import _read_document, _word_runs
from spelling_checker.checker import SpellingChecker
from spelling_checker.gap_model import GapModel, ProtectedSpan, apply_gaps

PRIOR_TRACE_SHA256 = "d699dccd785ad5bbbf5a1175bbbc89823e5308cb9bb7a5f04cb9f531ac94e414"
CORPUS_SHA256 = "db389a911b011aa82fb194352965226a14548310c1a028f6041b1619c7f2dc65"
CORPUS_COUNTS = (615, 508)
SIDES = ("corrupt", "clean")


def load_corpus(raw: bytes) -> tuple[int, list[str]]:
    """Keep the first original text for each boundary-index content signature."""
    ids = set()
    documents = {}
    for number, line in enumerate(BytesIO(raw), 1):
        doc_id, text = _read_document(line, number)
        if doc_id in ids:
            raise ValueError(f"Duplicate document id on corpus line {number}")
        ids.add(doc_id)
        signature = hashlib.sha256()
        for words in _word_runs(text):
            signature.update((" ".join(words) + "\n").encode("ascii"))
        documents.setdefault(signature.digest(), text)
    return len(ids), list(documents.values())


def rank_batch(
    texts: Iterable[str],
    model: GapModel,
    protected_spans: Callable[[str], Iterable[ProtectedSpan]],
    budgets: Iterable[int],
) -> list[dict]:
    """Score one cohort side using only inputs, protection and raw proposal counts."""
    rows = []
    for text, budget in zip(texts, budgets, strict=True):
        if type(budget) is not int or budget < 0:
            raise ValueError("A raw proposal budget must be a nonnegative integer")
        spans = sorted(protected_spans(text))
        rows.append((text, budget, spans, model.rank(text, spans)))

    cohort = [
        (index, gap) for index, (_, _, _, ranked) in enumerate(rows) for gap in ranked
    ]
    cohort.sort(key=lambda pair: pair[1].rank_key(pair[0]))
    pooled = [[] for _ in rows]
    for index, gap in cohort[: sum(budget for _, budget, _, _ in rows)]:
        pooled[index].append(gap)

    return [
        {
            "gaps": [
                [
                    gap.offset,
                    gap.present,
                    gap.radius,
                    gap.present_count,
                    gap.absent_count,
                ]
                for gap in sorted(ranked, key=lambda gap: gap.offset)
            ],
            "protected": [list(span) for span in spans],
            "outputs": {
                arm: apply_gaps(
                    text, (gap.gap for gap in pool if gap.high_confidence), spans
                )
                for arm, pool in (
                    ("per_line", ranked[:budget]),
                    ("pooled", pooled[index]),
                    ("threshold", ranked),
                )
            },
        }
        for index, (text, budget, spans, ranked) in enumerate(rows)
    ]


def prior_budgets(rows, prior):
    if (
        type(prior) is not dict
        or type(prior.get("version")) is not int
        or prior["version"] != 1
        or prior.get("acl_reservation_sha256_lf") != acl.RESERVATION_SHA
        or type(prior.get("rows")) is not list
        or len(prior["rows"]) != len(rows)
    ):
        raise ValueError("Prior trace version, ACL reservation or row count differs")
    budgets = {side: [] for side in SIDES}
    for index, ((_, _, source), record) in enumerate(
        zip(rows, prior["rows"], strict=True)
    ):
        if (
            type(record) is not dict
            or type(record.get("index")) is not int
            or record["index"] != index
            or record.get("source") != source
        ):
            raise ValueError(f"Prior trace row identity differs at {index}")
        for side in SIDES:
            raw = record[side]["raw"]
            if type(raw) is not list:
                raise ValueError(f"Invalid prior raw proposals at row {index} ({side})")
            budgets[side].append(len(raw))
    return budgets


def run(args):
    if args.trace.exists():
        raise ValueError("Private trace path already exists")
    prior_raw = args.prior_trace.read_bytes()
    if acl.sha(prior_raw) != PRIOR_TRACE_SHA256:
        raise ValueError("Prior candidate-ceiling trace SHA-256 differs")
    corpus_raw = args.corpus.read_bytes()
    if acl.sha(corpus_raw) != CORPUS_SHA256:
        raise ValueError("Training corpus SHA-256 differs")
    rows = acl.inputs(args.acl_dir)
    budgets = prior_budgets(rows, json.loads(prior_raw))
    validate_environment(args.data_dir)
    checker = SpellingChecker(args.data_dir, split_policy="unique", **FLAGS)
    count, texts = load_corpus(corpus_raw)
    if (count, len(texts)) != CORPUS_COUNTS:
        raise ValueError("Training corpus document counts differ")
    model = GapModel.fit(texts)
    sides = {
        side: rank_batch(
            (row[column] for row in rows),
            model,
            checker._protected_spans,
            budgets[side],
        )
        for column, side in enumerate(SIDES)
    }
    trace = {
        "version": 1,
        "corpus_sha256": CORPUS_SHA256,
        "rows": [
            {
                "index": index,
                "source": source,
                **{side: sides[side][index] for side in SIDES},
            }
            for index, (_, _, source) in enumerate(rows)
        ],
    }
    raw = (json.dumps(trace, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
    with args.trace.open("xb") as stream:
        stream.write(raw)
    return {"rows": len(rows), "trace_sha256": acl.sha(raw)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("acl-dir", "corpus", "data-dir", "prior-trace", "trace"):
        parser.add_argument("--" + name, type=Path, required=True)
    try:
        summary = run(parser.parse_args())
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(2, f"Ranked-gap execution failed ({type(error).__name__})\n")
    print(json.dumps(summary, sort_keys=True))


if __name__ == "__main__":
    main()
