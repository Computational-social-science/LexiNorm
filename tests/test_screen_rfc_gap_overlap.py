import hashlib
import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def overlap(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "validation"))
    return importlib.import_module("screen_rfc_gap_overlap")


def test_whole_and_partial_passages_are_distinct(overlap):
    rows = [
        ("ALPHA beta gamma delta epsilon zeta eta theta", "vex", "first"),
        ("alpha beta gamma delta epsilon zeta eta", "different phrase", "first"),
        (
            "wrong alpha beta gamma delta epsilon zeta eta theta end",
            "no match",
            "second",
        ),
        ("alpha beta gamma delta epsilon zeta eta other", "ALPHA", "first"),
    ]
    software = [
        "Alpha beta gamma delta epsilon zeta eta theta",
        "other alpha beta gamma delta epsilon zeta eta theta suffix",
        "short exact",
        "vex beta gamma delta epsilon zeta eta",
    ]
    rfc = [
        "ALPHA BETA GAMMA DELTA EPSILON ZETA ETA THETA!",
        "different prefix alpha beta gamma delta epsilon zeta eta theta",
        "short exact",
        "unmatched",
    ]
    public, private = overlap.screen(rows, software, rfc)
    assert public["software_vs_rfc"] == {
        "full_document": {"software_documents": 2, "rfc_documents": 2},
        "eight_tokens": {
            "software_documents": 2,
            "rfc_documents": 2,
            "distinct_passages": 1,
        },
    }
    assert public["acl_vs_rfc"] == {
        "eight_tokens": {
            "sides": 2,
            "sides_by_input": {"corrupt": 2, "clean": 0},
            "rows": 2,
            "source_files": 2,
            "rfc_documents": 2,
        },
        "full_window": {
            "sides": 3,
            "sides_by_input": {"corrupt": 2, "clean": 1},
            "rows": 3,
            "source_files": 1,
            "rfc_documents": 2,
        },
    }
    assert private["acl_vs_rfc"] == {
        "eight_tokens": {"clean": [], "corrupt": [0, 2]},
        "full_window": {"clean": [3], "corrupt": [0, 1]},
    }


def test_full_query_rechecks_entire_window_at_each_prefix_occurrence(overlap):
    prefix = "a b c d e f g h"
    rfc = [f"{prefix} wrong {prefix} right"]
    rows = [(f"{prefix} right", f"{prefix} another", "same")]
    public, private = overlap.screen(rows, ["short document"], rfc)
    assert private["acl_vs_rfc"]["full_window"] == {"corrupt": [0], "clean": []}
    assert public["acl_vs_rfc"]["eight_tokens"]["sides"] == 2
    assert public["acl_vs_rfc"]["eight_tokens"]["rows"] == 1


def write_corpus(path, entries):
    path.write_bytes(
        b"".join(
            json.dumps({"id": key, "text": value}).encode("utf-8") + b"\n"
            for key, value in entries
        )
    )
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_corpus_pins_and_training_signatures(overlap, tmp_path):
    path = tmp_path / "corpus.jsonl"
    digest = write_corpus(path, [("a", "ONE two"), ("b", "one two")])
    assert overlap.authenticated_corpus(path, digest, (2, 1)) == ["ONE two"]
    with pytest.raises(ValueError, match="canonical document count"):
        overlap.authenticated_corpus(path, digest, (2, 2))
    with pytest.raises(ValueError, match="fingerprint differs"):
        overlap.authenticated_corpus(path, "0" * 64, (2, 1))
    digest = write_corpus(path, [("a", "one two"), ("a", "different words")])
    with pytest.raises(ValueError, match="Duplicate document id"):
        overlap.authenticated_corpus(path, digest, (2, 2))


def test_cli_splits_aggregate_from_private_row_witness(overlap, monkeypatch, tmp_path):
    rfc = tmp_path / "rfc.jsonl"
    software = tmp_path / "software.jsonl"
    monkeypatch.setattr(
        overlap, "RFC_SHA256", write_corpus(rfc, [("r", "short result")])
    )
    monkeypatch.setattr(
        overlap, "CORPUS_SHA256", write_corpus(software, [("s", "another result")])
    )
    monkeypatch.setattr(overlap, "RFC_COUNTS", (1, 1))
    monkeypatch.setattr(overlap, "CORPUS_COUNTS", (1, 1))
    monkeypatch.setattr(
        overlap, "inputs", lambda _: [("short", "result", "private-source-token")]
    )
    public, private = tmp_path / "public.json", tmp_path / "private.json"
    args = [
        "--acl-dir",
        str(tmp_path),
        "--rfc-corpus",
        str(rfc),
        "--software-corpus",
        str(software),
        "--summary",
        str(public),
        "--private",
        str(private),
    ]
    overlap.main(args)
    assert b"private-source-token" not in public.read_bytes()
    assert (
        json.loads(public.read_bytes())["private_sha256"]
        == hashlib.sha256(private.read_bytes()).hexdigest()
    )
    assert json.loads(private.read_bytes())["acl_vs_rfc"]["full_window"] == {
        "clean": [0],
        "corrupt": [0],
    }
    before = public.read_bytes(), private.read_bytes()
    with pytest.raises(SystemExit) as error:
        overlap.main(args)
    assert error.value.code == 2
    assert before == (public.read_bytes(), private.read_bytes())
