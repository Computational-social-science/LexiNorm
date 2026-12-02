import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "validation"))
import edition_context_policy as study  # noqa: E402
from clean_census_matched import Case, comparison  # noqa: E402


def xhtml(body):
    return f"""<html xmlns="http://www.w3.org/1999/xhtml"
        xmlns:epub="http://www.idpf.org/2007/ops"><body>{body}</body></html>""".encode()


def test_only_distinct_other_eligible_body_paragraphs():
    raw = xhtml(
        '<p epub:type="frontmatter">Outside.</p>'
        '<section epub:type="bodymatter"><p>My target paragraph.</p>'
        "<p>Prefix my TARGET para graph suffix.</p>"
        '<section epub:type="bodymatter"><p>Case Form.</p>'
        "<p>CASE   FORM.</p><p>Excluded<br/>line.</p><p>Excluded<img/>image.</p>"
        '<p>Excluded<a epub:type="noteref">note</a>.</p></section>'
        "<p>Other surviving line.</p></section>"
    )
    assert study.context_paragraphs(raw, 1, "My target para graph.") == (
        "Case Form.",
        "Other surviving line.",
    )
    with pytest.raises(ValueError, match="bound target ordinal"):
        study.context_paragraphs(raw, 0, "Outside.")


def test_frequency_counts_exact_tokens_and_space_only_pairs():
    paragraphs = ("Timestamp TIMESTAMP timesTampy", "Time, stamp", "TIME STAMP")
    closed, opened = study.counts_for(paragraphs)
    assert closed["timestamp"] == 1
    assert closed["timestampy"] == 1
    assert opened["time", "stamp"] == 1
    assert not closed["time stamp"]
    assert study.preference("A timestamp.", 6, False, (closed, opened)) == 0
    with pytest.raises(ValueError, match="between ASCII"):
        study.preference("x-y", 1, False, (closed, opened))


def test_context_veto_addition_wrong_work_and_weak_gap():
    inputs = ["timestamp", "time stamp", "clock face"]
    pool = [(0, 4, False), (1, 4, True)]
    endorsed = [pool[0]]
    closed = study.counts_for(("A timestamp.", "Another TIMESTAMP."))
    opened = study.counts_for(("A time stamp.", "Another TIME STAMP."))
    own = [closed, closed, closed]
    wrong = [opened, opened, opened]
    assert study.context_choices(pool, endorsed, inputs, own, wrong) == {
        "veto": [],
        "combined": [pool[1]],
        "shuffled": [pool[0]],
    }
    assert (
        study.preference(
            "timestamp",
            4,
            False,
            study.counts_for(
                ("a timestamp", "b timestamp", "a time stamp", "b time stamp")
            ),
        )
        == 0
    )


def test_literal_replay_reports_retention_and_issuance():
    cases = [
        Case("a", "time stamp", "timestamp", 4, ((4, True),)),
        Case("b", "door bell", "doorbell", 4, ()),
    ]
    pool = [(0, 4, True), (1, 4, True)]
    rfc = [pool[0]]
    context = {"a": ("a timestamp", "b timestamp"), "b": ("a doorbell", "b doorbell")}
    previous = comparison(cases, "merge", pool, rfc, 8)
    report, private = study.evaluate(cases, "merge", pool, rfc, 8, context, previous)
    arms = report["arms"]
    assert arms["combined"]["totals"]["exact"] == 2
    assert arms["combined"]["paired_against"]["rfc"]["repairs"] == {
        "retained": 1,
        "gained": 1,
        "lost": 0,
    }
    assert arms["combined_local"]["totals"]["edits"] == 2
    assert arms["shuffled"]["totals"]["exact"] == 1
    assert private[1]["choices"]["combined"] == [(4, True)]
    assert private[1]["shuffled_work"] == "a"
    with pytest.raises(ValueError, match="prior report"):
        study.evaluate(cases, "merge", pool, rfc, 8, context, {})


def test_misleading_context_can_remove_a_necessary_edit():
    cases = [
        Case("a", "time stamp", "timestamp", 4, ((4, True),)),
        Case("b", "door bell", "doorbell", 4, ()),
    ]
    pool = [(0, 4, True), (1, 4, True)]
    rfc = [pool[0]]
    contexts = {"a": ("each time stamp", "any time stamp"), "b": ()}
    previous = comparison(cases, "merge", pool, rfc, 8)
    report, _ = study.evaluate(cases, "merge", pool, rfc, 8, contexts, previous)
    assert report["arms"]["veto"]["paired_against"]["rfc"]["repairs"]["lost"] == 1
    assert report["combined_fixed_issuance_feasible"] is False
    assert "combined_local" not in report["arms"]


def test_registered_gates_require_identity_recovery_and_attribution():
    def arm(exact, altered=0, lost=0, recovered=0):
        return {
            "totals": {"exact": exact, "works_altered": altered},
            "paired_against": {"rfc": {"repairs": {"lost": lost}}},
            "previous_control_only_repairs_recovered": {
                "union": {"recovered": recovered}
            },
        }

    clean = {"combined": arm(96), "veto": arm(96), "shuffled": arm(95, altered=1)}
    split = {"combined": arm(7, recovered=1), "veto": arm(6), "shuffled": arm(6)}
    merge = {"combined": arm(29, recovered=1), "veto": arm(28), "shuffled": arm(28)}
    conditions = {
        direction: {"arms": part}
        for direction, part in zip(study.ARMS, (clean, split, merge), strict=True)
    }
    assert all(
        rule["status"] == "PASS" for rule in study.gate_conditions(conditions).values()
    )
    split["combined"] = arm(7, lost=1, recovered=1)
    assert study.gate_conditions(conditions)["combined"]["status"] == "FAIL"
    for part in (clean, split, merge):
        part["shuffled"] = part["combined"]
    assert (
        study.gate_conditions(conditions)["same_work_attribution"]["status"] == "OPEN"
    )
    merge["combined"] = arm(29, recovered=0)
    assert study.gate_conditions(conditions)["combined"]["status"] == "FAIL"


def test_cli_rejects_changed_digest_without_outputs(tmp_path):
    frame = tmp_path / "bad-frame.json"
    frame.write_text("{}", encoding="utf-8")
    common = tmp_path / "output.json"
    private = tmp_path / "private.json"
    proc = subprocess.run(
        [
            sys.executable,
            str(Path(study.__file__)),
            "--frame",
            str(frame),
            "--output",
            str(common),
            "--private-output",
            str(private),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 2, proc.stderr
    assert "Frozen digest differs" in proc.stderr
    assert not common.exists() and not private.exists()
