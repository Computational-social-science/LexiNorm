import importlib
import json
from pathlib import Path

import pytest

from spelling_checker.boundary_context import BoundaryContext, build_boundary_context
from spelling_checker.gap_model import Gap, ScoredGap


@pytest.fixture
def selector(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "validation"))
    return importlib.import_module("lexinorm_rfc_gap_selection")


def build_index(tmp_path, texts):
    corpus = tmp_path / "corpus.jsonl"
    corpus.write_text(
        "".join(
            json.dumps({"id": str(index), "text": text}) + "\n"
            for index, text in enumerate(texts)
        ),
        encoding="utf-8",
    )
    index = tmp_path / "context.sqlite"
    build_boundary_context(corpus, index)
    return index


def strong(offset, odds, present=False):
    counts = (0, odds - 1) if present else (odds - 1, 0)
    return ScoredGap(Gap(offset, present), 1, *counts)


def test_single_flank_max_ties_and_toggle_direction(selector, tmp_path):
    index = build_index(
        tmp_path,
        ["use in put only", "use in put today", "face input here", "my input here"],
    )
    context = BoundaryContext(index)
    closed = "use input here"
    opened = "use in put here"
    split = strong(6, 19)
    merge = strong(6, 19, present=True)
    assert selector.flank_evidence(closed, split, context) == ("left", 0, 2)
    assert selector.flank_evidence(opened, merge, context) == ("left", 0, 2)
    assert selector.flank_evidence("check input here", strong(8, 19), context) == (
        "right",
        2,
        0,
    )
    assert selector.flank_evidence("input", strong(2, 19), context) == (None, 0, 0)
    assert selector.flank_evidence("use input2", split, context) == (None, 0, 0)
    assert selector.evidence_tier(False, 0, 2) == 1
    assert selector.evidence_tier(True, 0, 2) == -1
    assert selector.evidence_tier(True, 2, 0) == 1
    assert selector.evidence_tier(False, 2, 0) == -1
    assert selector.evidence_tier(False, 3, 3) == 0
    assert selector.evidence_tier(False, 0, 1) == 0
    with pytest.raises(ValueError, match="Gap cannot toggle"):
        selector.flank_evidence("use in  put here", merge, context)


def test_matched_allocation_preserves_rfc_stratum_counts(selector, tmp_path):
    index = build_index(
        tmp_path,
        [
            "use in put only",
            "use in put today",
            "store data base now",
            "store data base soon",
        ],
    )
    context = BoundaryContext(index)
    rows = [
        ("use input here", [strong(6, 19)]),
        ("same elsewhere", [strong(2, 50)]),
        ("store database now", [strong(10, 25), strong(11, 30)]),
        ("term elsewhere", [strong(2, 45)]),
    ]
    observed = selector.select_side(rows, 2, context)
    assert observed == {
        "requested": 2,
        "matched_feasible": True,
        "evidence": [
            [1, 2, "right", 0, 0],
            [3, 2, "right", 0, 0],
            [2, 11, "left", 0, 0],
            [2, 10, "left", 0, 2],
            [0, 6, "left", 0, 2],
        ],
        "local": [[1, 2], [3, 2]],
        "rfc": [[2, 10], [0, 6]],
        "allocation": [[1, 2], [2, 11]],
    }
    underfilled = selector.select_side(rows, 6, context)
    assert underfilled["matched_feasible"] is False
    assert underfilled["local"] == underfilled["rfc"] == underfilled["allocation"] == []
    assert underfilled["evidence"] == observed["evidence"]
    with pytest.raises(ValueError, match="Duplicate offset"):
        selector.select_side([("string", [strong(2, 19), strong(2, 20)])], 1, context)


def test_pinned_write_once_witness_excludes_labels(selector, tmp_path, monkeypatch):
    index = build_index(tmp_path, ["use in put"])
    context = BoundaryContext(index)
    ranked = tmp_path / "ranked.json"
    ranked.write_text(
        json.dumps(
            {
                "version": 1,
                "rows": [
                    {
                        "index": 0,
                        "source": "source identifier",
                        "corrupt": {"gaps": [[6, False, 1, 20, 0]]},
                        "clean": {"gaps": [[6, True, 1, 0, 20]]},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(selector, "RANKED_TRACE_SHA256", selector.file_sha256(ranked))
    monkeypatch.setattr(selector, "MATCHED_BUDGETS", {"corrupt": 1, "clean": 2})
    monkeypatch.setattr(
        selector.acl,
        "inputs",
        lambda _: [("use input here", "use in put here", "source identifier")],
    )
    freeze = tmp_path / "freeze.json"
    freeze.write_text(
        json.dumps(
            {
                "schema": "lexinorm-rfc-context-freeze-v1",
                "context_index_sha256": selector.file_sha256(index),
                "corpus_sha256": context.provenance.corpus_sha256,
                "input_documents": 1,
                "unique_documents": 1,
                "plan_sha256": "0" * 64,
                "corpus_provenance_sha256": "0" * 64,
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(selector, "RFC_FREEZE", freeze)
    witness = tmp_path / "private.json"
    summary = selector.run(tmp_path, ranked, index, witness)
    original = witness.read_bytes()
    assert b"source identifier" not in original and b"use input" not in original
    assert summary["selection_sha256"] == selector.file_sha256(witness)
    assert summary["matched_feasible"] == {"corrupt": True, "clean": False}
    with pytest.raises(FileExistsError):
        selector.run(tmp_path, ranked, index, witness)
    assert witness.read_bytes() == original
    with index.open("ab") as stream:
        stream.write(b"tamper")
    with pytest.raises(ValueError, match="Frozen RFC index SHA-256"):
        selector.run(tmp_path, ranked, index, tmp_path / "tampered.json")
