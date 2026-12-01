"""Planted controls for the software-document replay."""

import importlib
import json
from pathlib import Path

import pytest

from spelling_checker.boundary_context import build_boundary_context


@pytest.fixture
def software(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "validation"))
    return importlib.import_module("lexinorm_software_context")


@pytest.fixture
def corpus(tmp_path):
    (tmp_path / "improved_symspell_dict.txt").write_bytes(
        b"blue|100\nberry|100\nblueberryand|100\nand|100\n"
        b"note|100\nwood|100\nred|100\nbook|100\n"
    )
    (tmp_path / "improved_bigram_dict.txt").write_bytes(b"blue berry|100\n")
    (tmp_path / "whitelist.txt").write_bytes(b"\n")
    return tmp_path / "corpus.jsonl", tmp_path / "index.sqlite3"


def build(paths, documents):
    texts, index = paths
    texts.write_bytes(
        "".join(
            json.dumps({"id": str(i), "text": text}) + "\n"
            for i, text in enumerate(documents)
        ).encode("utf-8")
    )
    build_boundary_context(texts, index)


def test_real_arms_protect_a_closed_term_and_can_lose_a_valid_repair(software, corpus):
    build(
        corpus,
        ["Note blueberry red.", "note blueberry wood.", "blue berry."],
    )
    arms, _, counts = software.checker_arms(corpus[0].parent, *corpus)
    assert counts["blueberry"] == 2
    assert arms["unique"].correct_text("note blueberry") == "note blue berry"
    assert arms["candidate"].correct_text("note blueberry") == "note blueberry"
    assert arms["term"].correct_text("note blueberry") == "note blueberry"
    assert arms["candidate"].correct_text("note, blueberry") == "note, blue berry"
    assert arms["term"].correct_text("note, blueberry") == "note, blueberry"
    repair = {"typo": "blueberry", "clean": "blue berry"}
    assert software.historical._correct_pair(arms["unique"], repair)[0]["typo_exact"]
    assert software.historical._correct_pair(arms["candidate"], repair)[0]["typo_exact"]
    assert not software.historical._correct_pair(arms["term"], repair)[0]["typo_exact"]
    for engine in arms.values():
        assert list(engine._join_candidates("blueberry and"))
        assert list(engine._split_candidates("blueberry and"))
        assert engine._nonoverlapping_boundary_edits("blueberry and", []) == {}


def test_open_neighbor_support_stops_only_the_anchored_veto(software, corpus):
    build(corpus, ["Note blueberry red.", "note blueberry wood.", "note blue berry."])
    arms, _, _ = software.checker_arms(corpus[0].parent, *corpus)
    assert arms["candidate"].correct_text("note blueberry") == "note blue berry"
    assert arms["term"].correct_text("note blueberry") == "note blueberry"


def test_df_uses_normalized_document_and_whole_token_boundaries(software, corpus):
    build(
        corpus,
        [
            "blueberry blueberry blueberry note.",
            "BLUEBERRY blueberry blueberry note!",
            "blueberry’text blueberry1 blueberry_ blueberryé.",
            "🙂",
            "!",
        ],
    )
    arms, context, counts = software.checker_arms(corpus[0].parent, *corpus)
    assert context.provenance.input_documents == 5
    assert context.provenance.unique_documents == 2
    assert counts["blueberry"] == 1
    assert arms["term"].correct_text("blueberry") == "blue berry"
    with corpus[0].open("ab") as out:
        out.write(b'{"id":"new","text":"blueberry add"}\n')
    with pytest.raises(ValueError, match="index metadata"):
        software.checker_arms(corpus[0].parent, *corpus)


def test_term_scoring_uses_the_paired_case_contract(software):
    outputs = [
        {
            "id": "known",
            "unique": {"clean_changed": True, "typo_exact": False},
            "term": {"clean_changed": False, "typo_exact": False},
        }
    ]
    outputs += [
        {
            "id": str(i),
            "unique": {"clean_changed": False, "typo_exact": True},
            "term": {"clean_changed": False, "typo_exact": i != 6},
        }
        for i in range(7)
    ]
    summary = software.term_summary(
        outputs, [{"term_veto": True}], {"known"}, set("0123456")
    )
    assert summary["status"] == "FAIL"
    assert summary["primary"] == {"preserved_closed": 1, "retained_split_exact": 6}
    assert summary["vetoes"] == 1
    assert summary["paired"]["typo_exact"] == {"candidate_only": 0, "unique_only": 1}
    assert summary["paired"]["clean_changed"] == {"candidate_only": 0, "unique_only": 1}


# Run the same 72 planted pairs used to exercise the previously frozen baseline.
@pytest.fixture
def study(tmp_path, monkeypatch, software):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parent))
    planted_rfc = importlib.import_module("test_rfc_context")
    args, published, _, _ = planted_rfc.planted.__wrapped__(
        tmp_path, monkeypatch, software.rfc
    )
    freeze = json.loads(args.freeze.read_bytes())
    freeze["schema"] = software.FREEZE_SCHEMA
    manifest = json.loads(args.corpus_provenance.read_bytes())
    manifest["schema"] = software.MANIFEST_SCHEMA
    freeze["corpus_provenance_sha256"] = planted_rfc.write_json(
        args.corpus_provenance, manifest
    )
    planted_rfc.write_json(args.freeze, freeze)
    monkeypatch.setattr(software, "sys", software.rfc.sys)
    monkeypatch.setattr(software, "version", software.rfc.version)
    return args, published


def test_three_arm_trace_and_frozen_guards(software, study):
    args, published = study
    report = software.run(args)
    raw = args.trace.read_bytes()
    trace = json.loads(raw)
    assert len(trace["outputs"]) == report["baseline_parity"]["checked"] == 72
    assert len(trace["queries"]) == report["query_count"] == 9
    assert report["status"] == "PASS"
    assert report["term"]["status"] == "FAIL"
    assert report["term"]["primary"] == {
        "preserved_closed": 2,
        "retained_split_exact": 0,
    }
    assert trace["outputs"][2]["text_outputs"]["term"]["typo"] == "blueberry"
    assert all(
        query["term_df"] == 2 and query["term_veto"] for query in trace["queries"]
    )
    with pytest.raises(FileExistsError, match="Private trace"):
        software.run(args)
    with args.context_index.open("ab") as stream:
        stream.write(b"changed")
    with pytest.raises(ValueError, match="context_index_sha256"):
        software.frozen_inputs(args)
    independent = importlib.import_module("verify_context_counts")
    assert independent.verify(args.corpus.read_bytes(), raw, report)["vetoed"] == 1
    assert (
        independent.scored_cases(
            args.reference.read_bytes(), published.read_bytes(), trace, report
        )
        == 72
    )
