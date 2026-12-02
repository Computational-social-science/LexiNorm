"""Planted controls for the independent edition-context verifier."""

import json
import sys
from pathlib import Path

import pytest

from spelling_checker.gap_model import Gap, ScoredGap

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "validation"))
import edition_context_policy as primary  # noqa: E402
import verify_edition_context as verifier  # noqa: E402
from clean_census_matched import Case, comparison  # noqa: E402


def test_dom_excludes_target_clones_and_nonprose():
    raw = b"""<html xmlns="http://www.w3.org/1999/xhtml"
      xmlns:epub="http://www.idpf.org/2007/ops">
      <body><p>Frontmatter</p><section epub:type="bodymatter">
      <p>The Timestamp is ready.</p>
      <p>Quote The Time Stamp is ready here</p>
      <p><em>Timestamp</em> elsewhere</p>
      <p>timestamp   elsewhere</p>
      <p>Timestamp again</p>
      <p>Type<br/>Set</p><p>Timestamp <a epub:type="noteref">1</a></p>
      </section></body></html>"""
    assert verifier.get_paragraphs(raw, 1, "The Timestamp is ready.") == {
        "timestamp elsewhere": "Timestamp elsewhere",
        "timestamp again": "Timestamp again",
    }
    with pytest.raises(ValueError, match="target locator"):
        verifier.get_paragraphs(raw, 1, "The Time Stamp is ready.")


def test_ascii_counts_are_per_paragraph_and_space_only():
    counts = verifier.frequencies(
        {
            "first": "Stamp stamp time stamp now.",
            "second": "TIME STAMP! time, stamp time\u2014stamp.",
            "third": "timestamped prefixßtime-stamp",
            "fourth": "At timestamp.",
        }
    )
    assert counts[0]["stamp"] == 3
    assert counts[0]["timestamp"] == 1
    assert counts[1]["time", "stamp"] == 2
    assert counts[1]["stamp", "now"] == 1
    assert counts[1]["prefix", "time"] == 0


def test_positive_harmful_and_empty_decisions():
    closed = verifier.frequencies({"first": "timestamp now", "second": "A timestamp."})
    opened = verifier.frequencies(
        {"first": "time stamp now", "second": "A time stamp."}
    )
    empty = verifier.frequencies({})
    edge = (4, False)
    spaced = (4, True)
    assert not verifier.apply_rule("timestamp", [edge], [edge], closed, additions=False)
    assert verifier.apply_rule("timestamp", [edge], [], opened, additions=True) == [
        edge
    ]
    assert verifier.apply_rule("timestamp", [edge], [edge], empty, additions=True) == [
        edge
    ]
    assert not verifier.apply_rule("timestamp", [], [], opened, additions=True)
    assert verifier.apply_rule("time stamp", [spaced], [], closed, additions=True) == [
        spaced
    ]


def test_allocation_matches_candidate_count_groups_across_works():
    pool = [("a", 1, False), ("b", 1, False), ("c", 1, False), ("b", 3, False)]
    assert verifier.matches(pool, [("b", 3, False)]) == (
        [("a", 1, False)],
        [("b", 1, False)],
    )
    assert verifier.matches(pool, []) is None


def test_individual_loss_and_recovery_at_same_exact_total():
    records = {"a": ("time stamp", {}, ""), "b": ("time stamp", {}, "")}
    cases = dict.fromkeys(records, ("row", "timestamp", 4, ()))
    decisions = [
        {"work": "a", "choices": {"rfc": [(4, False)], "combined": [], "local": []}},
        {
            "work": "b",
            "choices": {"rfc": [], "combined": [(4, False)], "local": [(4, False)]},
        },
    ]
    outcomes = verifier.score(records, cases, decisions, "split")
    assert (
        outcomes["combined"]["totals"]["exact"]
        == outcomes["rfc"]["totals"]["exact"]
        == 1
    )
    assert outcomes["combined"]["paired_against"]["rfc"]["repairs"] == {
        "retained": 0,
        "gained": 1,
        "lost": 1,
    }
    assert outcomes["combined"]["previous_control_only_repairs_recovered"]["union"] == {
        "available": 1,
        "recovered": 1,
    }
    decisions[1]["choices"]["combined"] = [(4, True)]
    with pytest.raises(ValueError, match="stale"):
        verifier.score(records, cases, decisions, "split")


def test_frozen_witness_shape_matches_primary_on_planted_work_pair():
    records = {
        "a": (
            "The time stamp",
            {
                "a timestamp.": "a timestamp.",
                "timestamp. yes": "timestamp. yes",
            },
            "",
        ),
        "b": (
            "The time stamp",
            {
                "see time stamp": "see time stamp",
                "time stamp now": "time stamp now",
            },
            "",
        ),
    }
    rows = {
        "split": {
            work: (
                verifier.digest(f"v1/{work}/split".encode()),
                "The timestamp",
                8,
                edits,
            )
            for work, edits in (("a", [(8, False)]), ("b", []))
        }
    }
    strong_gap = ScoredGap(Gap(8, False), 2, 20, 0)

    class Model:
        def rank(self, text, protected):
            yield strong_gap

    private, eligible, strong, own, wrong = verifier.reconstruct(
        records, rows, Model(), lambda _: []
    )["split"]
    cases = [
        Case(work, text, records[work][0], target, tuple(baseline))
        for work, (_, text, target, baseline) in rows["split"].items()
    ]
    pool = [(0, 8, False), (1, 8, False)]
    baseline = pool[:1]
    expected, primary_witness = primary.evaluate(
        cases,
        "split",
        pool,
        baseline,
        eligible,
        {work: tuple(entry[1].values()) for work, entry in records.items()},
        comparison(cases, "split", pool, baseline, eligible),
    )
    assert (strong, own, wrong) == (
        expected["high_confidence_candidates"],
        expected["with_other_context"],
        expected["with_shuffled_context"],
    )
    assert private == primary_witness
    assert verifier.score(records, rows["split"], private, "split") == expected["arms"]


def test_dataset_loads_sealed_jsonl_before_replay(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    canonical = "The time stamp is ready for the current edition."
    page = (
        '<html xmlns="http://www.w3.org/1999/xhtml" '
        'xmlns:epub="http://www.idpf.org/2007/ops"><body epub:type="bodymatter">'
        f"<p>{canonical}</p><p>Another time stamp elsewhere.</p></body></html>"
    ).encode()
    census = {
        "replay_digests": {},
        "cohorts": {"all": {"observed": 2}},
        "works_with_source_locator": [],
    }
    for kind, work in (("original", "a"), ("complement", "b")):
        directory = tmp_path / kind
        directory.mkdir()
        path = "src/epub/chapter.xhtml"
        cached = cache / work / "revision" / path
        cached.parent.mkdir(parents=True)
        cached.write_bytes(page)
        locator = {
            "work": work,
            "commit": "revision",
            "path": path,
            "paragraph_index": 0,
            "objects": {path: verifier.digest(page)},
        }
        (directory / "locators.json").write_text(
            json.dumps([locator]), encoding="utf-8"
        )
        census["works_with_source_locator"].append({**locator, "partition": kind})
        input_lines, predictions = [], []
        for arm in verifier.KINDS:
            row_id = verifier.digest(f"v1/{work}/{arm}".encode())
            text, _ = verifier.planted(work, canonical, arm)
            input_lines.append(json.dumps({"id": row_id, "text": text}))
            predictions.append({"id": row_id, "edits": []})
        observations = "\n".join(input_lines).encode()
        choices = json.dumps({"rows": predictions}).encode()
        (directory / "input.jsonl").write_bytes(observations)
        (directory / "prediction.json").write_bytes(choices)
        census["replay_digests"][kind] = {
            "input_sha256": verifier.digest(observations),
            "private_predictions_sha256": verifier.digest(choices),
        }
    monkeypatch.setattr(verifier, "compare_source", lambda _cache, _locator: canonical)
    records, rows = verifier.dataset(
        tmp_path / "original", tmp_path / "complement", cache, census
    )
    assert records["a"][0] == canonical
    assert set(records) == set(rows["merge"]) == {"a", "b"}
    assert rows["clean"]["b"][1:] == (canonical, None, [])
    assert rows["split"]["a"][2] is not None
