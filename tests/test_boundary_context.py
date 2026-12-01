import hashlib
import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest

from spelling_checker.boundary_context import (
    BoundaryContext,
    BoundaryContextError,
    BoundaryEvidence,
    FlankEvidence,
    build_boundary_context,
)


def _corpus(path, texts):
    path.write_bytes(
        b"".join(
            (json.dumps({"id": str(index), "text": text}) + "\n").encode("utf-8")
            for index, text in enumerate(texts)
        )
    )
    return path


def _index(tmp_path, texts):
    corpus = _corpus(tmp_path / "corpus.jsonl", texts)
    output = tmp_path / "context #1.sqlite3"
    build_boundary_context(corpus, output)
    return BoundaryContext(output)


def _evidence(index, text):
    start = text.index("alot")
    return index.evidence(text, start, start + 4, "a", "lot")


def test_veto_follows_matching_context_and_accepts_tabs_and_case(tmp_path):
    index = _index(
        tmp_path, ["say alot here today", "SAY ALOT HERE again", "ask a lot elsewhere"]
    )
    text = "prefix! SaY \tALOT  hEre?"
    start = text.index("ALOT")
    evidence = index.evidence(text, start, start + 4, "A", "LOT")
    assert evidence == BoundaryEvidence(
        FlankEvidence("say", 2, 0), FlankEvidence("here", 2, 0)
    )
    assert evidence.veto and index.veto(text, start, start + 4, "a", "lot")
    wrong_context = _evidence(index, "keep alot quiet")
    assert wrong_context == BoundaryEvidence(
        FlankEvidence("keep", 0, 0), FlankEvidence("quiet", 0, 0)
    )
    assert not wrong_context.veto


def test_each_distinct_document_counts_once(tmp_path):
    index = _index(tmp_path, ["say alot, say alot", "SAY\tALOT!\nSAY  ALOT"])
    evidence = _evidence(index, "say alot")
    assert evidence.left == FlankEvidence("say", 1, 0)
    assert not evidence.veto
    source = tmp_path / "corpus.jsonl"
    assert (
        index.provenance.corpus_sha256
        == hashlib.sha256(source.read_bytes()).hexdigest()
    )
    assert index.provenance.input_documents == 2
    assert index.provenance.unique_documents == 1


@pytest.mark.parametrize("open_document", ["say a lot later", "people see a lot here"])
def test_open_evidence_on_either_flank_prevents_veto(tmp_path, open_document):
    index = _index(
        tmp_path, ["say alot here today", "say alot here again", open_document]
    )
    evidence = _evidence(index, "say alot here")
    left_open = int(open_document.startswith("say"))
    assert evidence == BoundaryEvidence(
        FlankEvidence("say", 2, left_open), FlankEvidence("here", 2, 1 - left_open)
    )
    assert not evidence.veto


@pytest.mark.parametrize(
    "barrier",
    [",", "\n", "\r\n", "\u00a0", "\u2028", "-", ";"],
)
def test_separators_block_a_query_flank_and_corpus_grams(tmp_path, barrier):
    index = _index(
        tmp_path,
        [
            "say alot here today",
            "say alot here again",
            f"say{barrier}a lot{barrier}here",
        ],
    )
    assert _evidence(index, f"say{barrier} alot").left is None
    assert _evidence(index, f"alot {barrier}here").right is None
    assert _evidence(index, "say alot here").veto


@pytest.mark.parametrize(
    "fragment",
    ["foo_say", "9say", "ísay", "中say", "x'say", "x’say", "a\u0300say", "x\u200dsay"],
)
def test_fragment_matching_is_rejected_by_builder_and_query(tmp_path, fragment):
    index = _index(tmp_path, [f"{fragment} alot", f"{fragment} alot again"])
    assert _evidence(index, f"{fragment} alot").left is None
    assert _evidence(index, "say alot").left == FlankEvidence("say", 0, 0)


def test_lone_anchor_and_quoted_word(tmp_path):
    index = _index(tmp_path, ["alot here today", "alot here again"])
    right_only = _evidence(index, "'alot here'")
    assert right_only == BoundaryEvidence(None, FlankEvidence("here", 2, 0))
    assert right_only.veto
    assert not _evidence(index, "alot").veto
    assert not _evidence(index, "alot here2").veto
    assert not _evidence(index, "_alot here").veto
    assert not index.veto("alot here", 0, 4, "an", "other")


@pytest.mark.parametrize(
    "second_record, error",
    [
        (b'{"id":"good","text":"same id"}\n', "Duplicate document id"),
        (b"invalid json\n", "Malformed corpus record"),
        (b'{"id":"two","text":"\xff"}\n', "Malformed corpus record"),
        (b'{"id":"one","id":"two","text":"ambiguous"}\n', "Duplicate JSON field"),
        (b'{"id":"two","text":"ok","optional":NaN}\n', "Invalid JSON constant"),
        (b'{"id":"two","text":42}\n', "Expected a nonempty string id"),
    ],
)
def test_bad_corpus_does_not_replace_existing_index(tmp_path, second_record, error):
    index = _index(tmp_path, ["say alot today", "say alot tomorrow"])
    original = index.path.read_bytes()
    corpus = tmp_path / "broken.jsonl"
    corpus.write_bytes(b'{"id":"good","text":"partial update"}\n' + second_record)
    with pytest.raises(BoundaryContextError, match=error):
        build_boundary_context(corpus, index.path)
    assert index.path.read_bytes() == original
    assert not list(tmp_path.glob("*.tmp"))
    assert _evidence(index, "say alot").veto


def test_invalid_index_fails_explicitly(tmp_path):
    unknown = tmp_path / "unknown.sqlite3"
    with pytest.raises(BoundaryContextError, match="Cannot read"):
        BoundaryContext(unknown)
    assert not unknown.exists()
    unknown.write_bytes(b"not sqlite")
    with pytest.raises(BoundaryContextError, match="Cannot read"):
        BoundaryContext(unknown)

    index = _index(tmp_path, ["say alot today"])
    with closing(sqlite3.connect(index.path)) as connection, connection:
        connection.execute("PRAGMA user_version = 99")
    with pytest.raises(BoundaryContextError, match="format or version"):
        BoundaryContext(index.path)


def test_invalid_frequency_fails_explicitly(tmp_path):
    index = _index(tmp_path, ["say alot today"])
    with closing(sqlite3.connect(index.path)) as connection, connection:
        connection.execute("UPDATE ngrams SET df = 9 WHERE gram = 'say alot'")
    with pytest.raises(BoundaryContextError, match="Invalid document frequency"):
        _evidence(index, "say alot")


def test_reader_has_no_retained_handle_and_rejects_replacement(tmp_path):
    index = _index(tmp_path, ["say alot today"])
    corpus = _corpus(tmp_path / "replacement.jsonl", ["say a lot today"])
    build_boundary_context(corpus, index.path)
    with pytest.raises(BoundaryContextError, match="changed since it was opened"):
        _evidence(index, "say alot")
    assert _evidence(BoundaryContext(index.path), "say alot").left == FlankEvidence(
        "say", 0, 1
    )


def test_cli_publishes_provenance_and_usable_index(tmp_path):
    corpus = _corpus(tmp_path / "cli.jsonl", ["say alot today", "say alot tomorrow"])
    output = tmp_path / "cli.sqlite3"
    script = (
        Path(__file__).resolve().parents[1] / "scripts" / "build_boundary_context.py"
    )
    command = [
        sys.executable,
        str(script),
        "--corpus",
        str(corpus),
        "--output",
        str(output),
    ]
    run = subprocess.run(
        command, cwd=tmp_path, check=True, capture_output=True, text=True
    )
    assert json.loads(run.stdout) == {
        "corpus_sha256": hashlib.sha256(corpus.read_bytes()).hexdigest(),
        "input_documents": 2,
        "unique_documents": 2,
    }
    assert _evidence(BoundaryContext(output), "say alot").veto
