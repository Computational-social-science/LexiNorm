"""Screen exact source overlap for the RFC spacing development comparison."""

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

from lexinorm_acl_assessment import RESERVATION_SHA, inputs, sha
from lexinorm_ranked_gaps import CORPUS_COUNTS, CORPUS_SHA256, SIDES, load_corpus

RFC_SHA256 = "9a2576e14d7215e964707c5248973cf8c51a1d0a94d4513d3f43cf76de8525c3"
RFC_COUNTS = (990, 990)
WIDTH = 8
WORDS = re.compile(r"[A-Za-z]+")


def tokens(text):
    return tuple(word.lower() for word in WORDS.findall(text))


def windows(words, width):
    for start in range(len(words) - width + 1):
        yield words[start : start + width]


def authenticated_corpus(path, digest, counts):
    raw = path.read_bytes()
    if sha(raw) != digest:
        raise ValueError(f"Corpus fingerprint differs for {path.name}")
    records, documents = load_corpus(raw)
    if (records, len(documents)) != counts:
        raise ValueError(
            f"Corpus record or canonical document count differs for {path.name}"
        )
    return documents


def summarize_acl(hits, rfc_documents, rows):
    return {
        "sides": len(hits),
        "sides_by_input": {
            side: sum(item[1] == side for item in hits) for side in SIDES
        },
        "rows": len({index for index, _ in hits}),
        "source_files": len({rows[index][2] for index, _ in hits}),
        "rfc_documents": rfc_documents,
    }


def screen(rows, software_documents, rfc_documents):
    software = [tokens(document) for document in software_documents]
    if any(not words for words in software):
        raise ValueError("Software source contains an empty normalized document")

    software_full = set(software)
    software_eight = {gram for words in software for gram in windows(words, WIDTH)}
    full_queries, eight_queries = defaultdict(list), defaultdict(set)
    for index, (corrupt, clean, _) in enumerate(rows):
        for side, text in zip(SIDES, (corrupt, clean), strict=True):
            query = tokens(text)
            if not query:
                raise ValueError("ACL contains an empty normalized window")
            case = (index, side)
            full_queries[query[:WIDTH]].append((case, query))
            for gram in windows(query, WIDTH):
                eight_queries[gram].add(case)

    short_widths = sorted({len(seed) for seed in full_queries if len(seed) < WIDTH})
    shared_full, shared_eight = set(), set()
    all_full, all_eight = set(), set()
    rfc_full, rfc_eight, rfc_acl_full, rfc_acl_eight = 0, 0, 0, 0
    for document in rfc_documents:
        words = tokens(document)
        if not words:
            raise ValueError("RFC source contains an empty normalized document")
        full = words in software_full
        if full:
            shared_full.add(words)
        rfc_full += full
        contains_software = False
        hit_full, hit_eight = set(), set()
        for start, gram in enumerate(windows(words, WIDTH)):
            if gram in software_eight:
                contains_software = True
                shared_eight.add(gram)
            hit_eight.update(eight_queries.get(gram, ()))
            for case, query in full_queries.get(gram, ()):
                if words[start : start + len(query)] == query:
                    hit_full.add(case)
        for width in short_widths:
            for gram in windows(words, width):
                hit_full.update(case for case, _ in full_queries.get(gram, ()))
        rfc_eight += contains_software
        rfc_acl_full += bool(hit_full)
        rfc_acl_eight += bool(hit_eight)
        all_full.update(hit_full)
        all_eight.update(hit_eight)

    acl_checks = {"full_window": all_full, "eight_tokens": all_eight}
    public = {
        "software_vs_rfc": {
            "full_document": {
                "software_documents": sum(words in shared_full for words in software),
                "rfc_documents": rfc_full,
            },
            "eight_tokens": {
                "software_documents": sum(
                    any(gram in shared_eight for gram in windows(words, WIDTH))
                    for words in software
                ),
                "rfc_documents": rfc_eight,
                "distinct_passages": len(shared_eight),
            },
        },
        "acl_vs_rfc": {
            "full_window": summarize_acl(all_full, rfc_acl_full, rows),
            "eight_tokens": summarize_acl(all_eight, rfc_acl_eight, rows),
        },
    }
    private = {
        "acl_vs_rfc": {
            check: {
                side: sorted(index for index, name in hits if name == side)
                for side in SIDES
            }
            for check, hits in acl_checks.items()
        }
    }
    return public, private


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("acl-dir", "rfc-corpus", "software-corpus", "summary", "private"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.summary.resolve() == args.private.resolve():
            raise ValueError("Public and private paths must differ")
        if args.summary.exists() or args.private.exists():
            raise ValueError("Both output paths must be new")
        rows = inputs(args.acl_dir)
        software = authenticated_corpus(
            args.software_corpus, CORPUS_SHA256, CORPUS_COUNTS
        )
        rfc = authenticated_corpus(args.rfc_corpus, RFC_SHA256, RFC_COUNTS)
        public, private = screen(rows, software, rfc)
        public.update(
            version=1,
            minimum_passage_tokens=WIDTH,
            acl={
                "rows": len(rows),
                "source_files": len({source for _, _, source in rows}),
                "reservation_sha256_lf": RESERVATION_SHA,
            },
            rfc={
                "sha256": RFC_SHA256,
                "jsonl_records": RFC_COUNTS[0],
                "canonical_documents": RFC_COUNTS[1],
            },
            software={
                "sha256": CORPUS_SHA256,
                "jsonl_records": CORPUS_COUNTS[0],
                "canonical_documents": CORPUS_COUNTS[1],
            },
        )
        private_bytes = encode({"version": 1, **private})
        public["private_sha256"] = sha(private_bytes)
        for path, data in (
            (args.private, private_bytes),
            (args.summary, encode(public)),
        ):
            with path.open("xb") as output:
                output.write(data)
    except (OSError, ValueError) as error:
        parser.exit(2, f"Overlap screen failed: {error}\n")


def encode(report):
    return (json.dumps(report, indent=2, sort_keys=True) + "\n").encode("utf-8")


if __name__ == "__main__":
    main()
