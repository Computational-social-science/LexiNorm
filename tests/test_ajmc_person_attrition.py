import pytest

from validation.ajmc_person_attrition import locate_cue, measure


def occurrence(
    ordinal, observed, ids, correct="no_match", manual=None, wrong="no_match"
):
    return {
        "page": "work_0001",
        "document": 2,
        "mention": ordinal,
        "observed": observed,
        "nel_lit_ids": ids,
        "correct": {"status": correct, "reading": manual},
        "wrong": {
            "status": wrong,
            "reading": "Another text" if wrong == "unique" else None,
        },
    }


@pytest.mark.parametrize(
    ("observed", "ids", "expected"),
    [
        ("missing", [], ("no_observed_key", None)),
        ("match", [], ("no_single_source_qid", None)),
        ("match", ["Q1", "Q2"], ("no_single_source_qid", None)),
        ("ambiguous_text", ["Q1"], ("no_unambiguous_pooled_target_qid", None)),
        ("ambiguous_qid", ["Q1"], ("no_unambiguous_pooled_target_qid", None)),
        ("mixed_nil", ["Q1"], ("no_unambiguous_pooled_target_qid", None)),
        ("match", ["Q2"], ("different_qid", None)),
        ("literal", ["Q1"], ("unchanged_target", None)),
        ("match", ["Q1"], ("changed_target", "mapped")),
    ],
)
def test_lookup_requires_single_literal_target_and_identity(observed, ids, expected):
    pooled = {
        "match": {"mapped": ["Q1", "Q1"]},
        "literal": {"literal": ["Q1"]},
        "mixed_nil": {"one": ["Q1", ""]},
        "ambiguous_text": {"one": ["Q1"], "two": ["Q1"]},
        "ambiguous_qid": {"one": ["Q1", "Q2"]},
    }
    assert locate_cue(occurrence(1, observed, ids), pooled) == expected


def test_attrition_keeps_nonunique_leads_and_hides_name_surfaces():
    rows = [
        occurrence(0, "Name", ["Q2"], "unique", "Correct"),
        occurrence(1, "Name", ["Q2"], "insufficient"),
        occurrence(2, "Name", ["Q2"], "unique", "Wrong", "unique"),
        occurrence(3, "Name", ["Q3"]),
        occurrence(4, "Name", ["Q2"], "ambiguous"),
    ]
    out = measure(rows, {"Name": {"Correct": ["Q2"]}})
    assert out["changed_lead_readings"]["correct"] == {
        "agrees": 1,
        "disagrees": 1,
        "unavailable": 2,
    }
    assert out["changed_lead_readings"]["wrong"]["disagrees"] == 1
    assert out["totals"]["different_qid"] == 1
    assert out["by_correct_status"]["changed_target"] == {
        "unique": 2,
        "ambiguous": 1,
        "insufficient": 1,
        "no_match": 0,
    }
    assert [row["mention"] for row in out["changed_leads"]] == [0, 1, 2, 4]
    assert set(out["changed_leads"][0]) == {
        "page",
        "document",
        "mention",
        "correct_status",
        "wrong_status",
        "correct_reading_vs_mapping",
        "wrong_reading_vs_mapping",
    }
