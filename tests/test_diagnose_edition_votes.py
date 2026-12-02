from types import SimpleNamespace

import pytest
from diagnose_edition_votes import focal_groups, summarize, vote_category, vote_pair
from verify_edition_context import frequencies, text_digest


@pytest.mark.parametrize(
    ("desired", "rival", "expected"),
    [
        (0, 0, "zero_both"),
        (1, 0, "desired_weak"),
        (0, 1, "rival_weak"),
        (2, 1, "desired_supported"),
        (1, 2, "rival_supported"),
        (2, 2, "tied_positive"),
    ],
)
def test_category_counts(desired, rival, expected):
    assert vote_category(desired, rival) == expected


def test_votes_preserve_or_toggle_the_observed_state():
    paragraphs = {"one": "Fine timestamp.", "two": "Older timestamp. Stamp again."}
    counts = frequencies(paragraphs)
    assert vote_pair("timestamp", (4, False), counts, want_toggle=False) == (2, 0)
    assert vote_pair("timestamp", (4, False), counts, want_toggle=True) == (0, 2)
    assert vote_pair("time stamp", (4, True), counts, want_toggle=True) == (2, 0)


def test_clean_diagnostic_takes_shared_works_and_union_of_wrong_coordinates():
    shared = "First timestamp."
    rfc_only = "Second timestamp."
    records = {
        "both": (shared, {}, ""),
        "rfc": (rfc_only, {}, ""),
    }
    cases = {
        "both": ("both", shared, None, [(10, False)]),
        "rfc": ("rfc", rfc_only, None, [(11, False)]),
    }
    decisions = [
        {"work": "both", "choices": {"rfc": [(10, False)], "combined": [(1, False)]}},
        {"work": "rfc", "choices": {"rfc": [(11, False)], "combined": []}},
    ]
    arms = {
        "combined": {
            "paired_against": {
                "rfc": {"exact": {"retained": 0, "gained": 1, "lost": 0}}
            }
        }
    }
    assert focal_groups("clean", records, cases, decisions, arms) == {
        "altered_by_both": {"both"}
    }
    entry = {
        **decisions[0],
        "context_sha256": text_digest({}),
        "shuffled_work": "rfc",
        "shuffled_context_sha256": text_digest({}),
    }
    entry["choices"]["shuffled"] = []
    model = SimpleNamespace(
        rank=lambda *_: [
            SimpleNamespace(offset=offset, present=False, high_confidence=True)
            for offset in (1, 10)
        ]
    )
    summary = summarize(
        {"both"}, "clean", records, cases, {"both": entry}, model, lambda _: ()
    )
    assert summary["inputs"] == 1
    assert summary["focal_positions"] == 2
    assert summary["paragraph_votes"]["same_work"]["categories"] == {"zero_both": 2}
    assert summary["policy_actions"]["combined"]["focal_edit_selected"] == 1
    assert summary["policy_actions"]["rfc"]["focal_edit_selected"] == 1


def test_missed_exact_repair_keeps_target_with_collateral_visible():
    own_context = {"a": "Install a local time stamp.", "b": "Update time stamp."}
    donor_context = {"c": "Read timestamp.", "d": "Find timestamp."}
    reference = "Read time stamp."
    other_reference = "Archive records."
    cases = {"work": ("opaque", "Read timestamp.", 9, [(9, False), (1, False)])}
    records = {
        "work": (reference, own_context, "data"),
        "donor": (other_reference, donor_context, "data"),
    }
    entry = {
        "work": "work",
        "context_sha256": text_digest(own_context),
        "shuffled_work": "donor",
        "shuffled_context_sha256": text_digest({"d": "Find timestamp."}),
        "choices": {
            "rfc": [(1, False), (9, False)],
            "combined": [(1, False), (9, False)],
            "local": [(9, False)],
            "allocation": [],
            "shuffled": [(9, False)],
        },
    }
    arms = {
        "combined": {
            "previous_control_only_repairs_recovered": {
                "union": {"available": 1, "recovered": 0}
            },
            "paired_against": {"rfc": {"repairs": {"gained": 0, "lost": 0}}},
        }
    }
    groups = focal_groups("split", records, cases, [entry], arms)
    assert groups == {
        "missed_control_only_repairs": {"work"},
        "added_combined_repairs": set(),
    }
    model = SimpleNamespace(
        rank=lambda *_: iter(
            [
                SimpleNamespace(offset=1, present=False, high_confidence=True),
                SimpleNamespace(offset=9, present=False, high_confidence=True),
            ]
        )
    )
    result = summarize(
        {"work"}, "split", records, cases, {"work": entry}, model, lambda _: ()
    )
    assert result["inputs"] == result["focal_positions"] == 1
    assert result["focal_positions_in_high_confidence_pool"] == 1
    assert result["paragraph_votes"]["same_work"]["categories"] == {
        "desired_supported": 1
    }
    assert result["paragraph_votes"]["shuffled"]["categories"] == {"rival_weak": 1}
    assert result["policy_actions"]["combined"] == {
        "focal_edit_selected": 1,
        "other_edits": 1,
        "focal_with_other_edits": 1,
        "focal_left_unchanged": 0,
    }
    arms["combined"]["previous_control_only_repairs_recovered"]["union"][
        "available"
    ] = 2
    with pytest.raises(ValueError, match="case sets differ"):
        focal_groups("split", records, cases, [entry], arms)
