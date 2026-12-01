"""Planted end-to-end controls for the RFC replay and its independent reader."""

import importlib
import json
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest

from spelling_checker.boundary_context import build_boundary_context

VALIDATION = Path(__file__).resolve().parents[1] / "validation"


@pytest.fixture
def replay(monkeypatch):
    monkeypatch.syspath_prepend(str(VALIDATION))
    return importlib.import_module("lexinorm_rfc_context")


def write_json(path, value):
    raw = (json.dumps(value) + "\n").encode()
    path.write_bytes(raw)
    return sha256(raw).hexdigest()


@pytest.fixture
def planted(tmp_path, monkeypatch, replay):
    args = SimpleNamespace(
        **{
            field: tmp_path / filename
            for field, filename in (
                ("freeze", "freeze.json"),
                ("plan", "plan.md"),
                ("corpus", "corpus.jsonl"),
                ("corpus_provenance", "provenance.json"),
                ("context_index", "context.sqlite3"),
                ("reference", "reference.json"),
                ("trace", "trace-private.json"),
            )
        },
        data_dir=tmp_path,
    )
    dictionaries = {
        "improved_symspell_dict.txt": "blue|100\nberry|100\nnote|100\nand|100\n",
        "improved_bigram_dict.txt": "blue berry|100\n",
        "whitelist.txt": "\n",
    }
    for name, content in dictionaries.items():
        (tmp_path / name).write_bytes(content.encode())
    dictionary_hashes = {n: replay.file_hash(tmp_path / n) for n in dictionaries}
    monkeypatch.setattr(replay.previous, "DICT_SHA", dictionary_hashes)
    monkeypatch.setattr(replay, "sys", SimpleNamespace(version_info=(3, 14, 2)))
    monkeypatch.setattr(replay, "version", replay.previous.DEPENDENCIES.__getitem__)
    monkeypatch.setattr(replay, "BASELINE_FULL", {"typo_exact": 7, "clean_changed": 2})
    args.plan.write_bytes(b"Frozen plan\r\n")
    args.corpus.write_bytes(planted_corpus())
    corpus_sha = replay.file_hash(args.corpus)
    build_boundary_context(args.corpus, args.context_index)
    provenance_sha = write_json(
        args.corpus_provenance,
        {
            "schema": replay.MANIFEST_SCHEMA,
            "selection": {"first": 8000, "last": 8999},
            "corpus": {
                "sha256": corpus_sha,
                "documents": 2,
                "bytes": args.corpus.stat().st_size,
            },
        },
    )
    write_json(
        args.freeze,
        {
            "schema": replay.FREEZE_SCHEMA,
            "plan_sha256": sha256(b"Frozen plan\n").hexdigest(),
            "corpus_sha256": corpus_sha,
            "corpus_provenance_sha256": provenance_sha,
            "context_index_sha256": replay.file_hash(args.context_index),
            "input_documents": 2,
            "unique_documents": 2,
        },
    )
    definitions = [("berry", "note blueberry"), ("berry", "and blueberry")]
    definitions += [("blueberry", "blue berry")] * 7
    definitions += [("blue", "berry")] * 63
    cases = [
        {"id": f"{i:02}", "typo": typo, "clean": clean}
        for i, (typo, clean) in enumerate(definitions)
    ]
    records = {
        row["id"]: {
            "id": row["id"],
            "kind": "split" if 2 <= i <= 8 else "ordinary",
            "candidate": {"typo_exact": 2 <= i <= 8, "clean_changed": i < 2},
            "lightweight": {"clean_changed": False},
        }
        for i, row in enumerate(cases)
    }
    reference_sha = write_json(args.reference, {"cases": cases})
    published = tmp_path / "historical-public.json"
    published_sha = write_json(published, {"records": list(records.values())})
    monkeypatch.setattr(replay.previous, "REFERENCE_SHA256", reference_sha)
    monkeypatch.setattr(replay.previous, "BOUNDARY_SHA256", published_sha)
    monkeypatch.setattr(replay.previous, "_cases", lambda path: (cases, records))
    closed, split = replay.previous._primary_cases(records)
    report = {
        "version": "lexinorm-context-development-v1",
        "verification": {"scored_cases": 72},
        "replay": {
            "published_sha256": published_sha,
            "reference_sha256": reference_sha,
            "data_sha256": dictionary_hashes,
            "dependencies": replay.previous.DEPENDENCIES,
            "python": "3.14.2",
            "status": "FAIL",
            "baseline_parity": {"checked": 72, "mismatch_ids": []},
            "primary": {
                "closed_ids": sorted(closed),
                "split_ids": sorted(split),
                "unique": replay.BASELINE_PRIMARY,
            },
            "full": {"unique": replay.BASELINE_FULL},
            "query_count": 9,
            "engine_sha256": replay.engine_hashes(),
        },
    }
    prior = tmp_path / "prior.json"
    monkeypatch.setattr(replay, "PRIOR_PATH", prior)
    monkeypatch.setattr(replay, "PRIOR_SHA256", write_json(prior, report))
    return args, published, records, report


def planted_corpus():
    return (
        b'{"id":"rfc8000","text":"Note blueberry red."}\n'
        b'{"id":"rfc8001","text":"note blueberry wood."}\n'
    )


def test_planted_replay_runs_real_checker_and_independent_verifier(replay, planted):
    args, published, _, _ = planted
    result = replay.run(args)
    trace_raw = args.trace.read_bytes()
    trace = json.loads(trace_raw)
    assert result["status"] == "PASS"
    assert result["vetoes"] == 1
    assert result["primary"]["candidate"] == {
        "preserved_closed": 1,
        "retained_split_exact": 7,
    }
    assert result["full"]["candidate"] == {"typo_exact": 7, "clean_changed": 1}
    assert trace["freeze_sha256_lf"] == result["freeze_sha256_lf"]
    independent = importlib.import_module("verify_context_counts")
    assert (
        independent.verify(args.corpus.read_bytes(), trace_raw, result)["vetoed"] == 1
    )
    assert (
        independent.scored_cases(
            args.reference.read_bytes(), published.read_bytes(), trace, result
        )
        == 72
    )
    with pytest.raises(FileExistsError, match="Private trace path"):
        replay.run(args)
    assert args.trace.read_bytes() == trace_raw


def test_insufficient_neighbor_support_is_determinate_failure(replay, planted):
    args, _, _, _ = planted
    args.corpus.write_bytes(planted_corpus().replace(b"blueberry", b"redwood"))
    build_boundary_context(args.corpus, args.context_index)
    freeze = json.loads(args.freeze.read_bytes())
    freeze["corpus_sha256"] = replay.file_hash(args.corpus)
    freeze["context_index_sha256"] = replay.file_hash(args.context_index)
    manifest = json.loads(args.corpus_provenance.read_bytes())
    manifest["corpus"].update(
        sha256=freeze["corpus_sha256"], bytes=args.corpus.stat().st_size
    )
    freeze["corpus_provenance_sha256"] = write_json(args.corpus_provenance, manifest)
    write_json(args.freeze, freeze)
    result = replay.run(args)
    assert result["status"] == "FAIL"
    assert result["vetoes"] == 0
    assert result["primary"]["candidate"] == replay.BASELINE_PRIMARY
    assert result["full"]["candidate"] == replay.BASELINE_FULL


@pytest.mark.parametrize(
    "field,value", [("plan_sha256", "bad"), ("unique_documents", True)]
)
def test_replay_rejects_malformed_freeze(replay, planted, field, value):
    args, _, _, _ = planted
    freeze = json.loads(args.freeze.read_bytes())
    freeze[field] = value
    write_json(args.freeze, freeze)
    with pytest.raises(ValueError, match="Invalid RFC freeze"):
        replay.run(args)
    assert not args.trace.exists()


def test_replay_rejects_changed_index(replay, planted):
    args, _, _, _ = planted
    with args.context_index.open("ab") as stream:
        stream.write(b"changed")
    with pytest.raises(ValueError, match="context_index_sha256"):
        replay.run(args)
    assert not args.trace.exists()


def test_replay_rejects_mismatched_prior_ids_even_if_hash_matches(
    replay, planted, monkeypatch
):
    args, _, _, report = planted
    report["replay"]["primary"]["closed_ids"][0] = "unregistered-example"
    monkeypatch.setattr(replay, "PRIOR_SHA256", write_json(replay.PRIOR_PATH, report))
    with pytest.raises(ValueError, match="earlier verified baseline"):
        replay.run(args)
    assert not args.trace.exists()
