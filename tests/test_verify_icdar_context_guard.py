from copy import deepcopy

import pytest
from verify_icdar_context_guard import (
    check_report,
    choose,
    label,
    lexicon,
    measure,
    observed_text,
    split_fields,
    summarize,
)
from verify_icdar_readable_distance import parse


def test_blind_projection_only_exposes_literal_ocr():
    assert observed_text(b"\xef\xbb\xbf[OCR_toInput]ab\r\ninvalid\nrest") == "ab"
    with pytest.raises(ValueError, match="literal OCR"):
        observed_text(b"[GS_aligned]ab\n")


@pytest.mark.parametrize(
    ("body", "present", "expected"),
    [
        ('"ONE" no! a b\u00a0three, FOUR', True, "retained"),
        ("one two ab three four", False, "retained"),
        ("one no ab lost four", False, "low_coverage"),
        ("one ab three four", False, "incomplete"),
        ("one two ab three", False, "incomplete"),
        ("one two ab 3four three", False, "retained"),
        ("one two ab —four th3ree", False, "low_coverage"),
    ],
)
def test_blind_fields_and_lexicon(body, present, expected):
    dictionary = lexicon(
        b"One|8\ntwo|1\nthree|3\nfour|2\nno|0\n"
        b"lost|-2\n3four|3\nnot valid|4\nweird|word|3\nz|NaN\n"
    )
    assert dictionary == {"one", "two", "three", "four"}
    fields, offsets = split_fields(body)
    offset = body.index("a b" if present else "ab") + 1
    assert label(offset, present, fields, offsets, dictionary) == expected


def test_controls_match_directions_and_native_priority_without_member_quotas():
    features = {
        (0, 1, False): "retained",
        (0, 6, True): "retained",
        (1, 4, False): "low_coverage",
        (1, 8, True): "low_coverage",
        (2, 2, True): "incomplete",
    }
    ordered = sorted(features, reverse=True)
    choices = choose(
        ["a", "b", "c"], features, dict(zip(ordered, range(5), strict=True))
    )
    assert choices == choose(
        ["a", "b", "c"], features, dict(zip(ordered, range(5), strict=True))
    )
    assert choices[0]["guard"] == [(1, False), (6, True)]
    assert choices[1]["native"] == [(4, False)]
    assert choices[2]["native"] == [(2, True)]
    assert {
        arm: sorted(present for row in choices for _, present in row[arm])
        for arm in ("guard", "native", "hash")
    } == dict.fromkeys(("guard", "native", "hash"), [False, True])


def test_transcription_and_anchor_comparison_detects_good_and_wrong_choices():
    raw = (
        b"[OCR_toInput]ab!c d!ef!gh\n"
        b"[OCR_aligned]a@b!c d!e@f!g@h\n"
        b"[GS_aligned]a b!c@d!e@x!g#h\n"
    )
    alignment = parse(raw)
    rfc = [(1, False), (4, True), (8, False), (11, False)]
    labels = dict(
        zip(rfc, ("retained", "retained", "low_coverage", "incomplete"), strict=True)
    )
    choices = {
        "copy": [],
        "rfc": rfc,
        "guard": rfc[:2],
        "native": rfc[1:3],
        "hash": rfc[:2],
    }
    record = measure("planted", alignment, choices, labels)
    assert record["arms"]["guard"]["anchor_gains"] == 2
    assert record["arms"]["native"]["anchor_unscorable"] == 1
    assert record["arms"]["guard"]["distance"] == record["arms"]["copy"]["distance"] - 2
    assert record["arms"]["native"]["distance"] == record["arms"]["copy"]["distance"]
    assert record["guard_isolated"]["improves"] == 2
    assert record["proxy"]["insert_space"]["incomplete"]["unreadable"] == 1
    assert record["proxy"]["insert_space"]["low_coverage"]["discordant"] == 1
    assert summarize([record])["status"] == "INDETERMINATE"


def test_verifier_rejects_submitted_distance_and_binding_changes():
    claim = {
        "arms": {"guard": {"distance": 100}},
        "bindings": {"witness": "expected"},
        "criteria": {},
        "guard_isolated": {},
        "members": [],
        "proxy": {},
        "status": "FAIL",
    }
    check_report(deepcopy(claim), claim)
    changed = deepcopy(claim)
    changed["arms"]["guard"]["distance"] = 99
    with pytest.raises(ValueError, match="arms differs"):
        check_report(changed, claim)
    changed = deepcopy(claim)
    changed["bindings"]["witness"] = "different"
    with pytest.raises(ValueError, match="report differs"):
        check_report(changed, claim)


def test_scientific_gate_distinguishes_target_selection_from_budget_only():
    alignment = parse(
        b"[OCR_toInput]ab!c d!ef!gh!ij\n"
        b"[OCR_aligned]a@b!c d!e@f!g@h!i@j\n"
        b"[GS_aligned]a b!c@d!e f!g@h!i@j\n"
    )
    rfc = [(1, False), (4, True), (8, False), (11, False), (14, False)]
    correct = rfc[:3]
    wrong = [rfc[1], *rfc[3:]]
    choices = {"copy": [], "rfc": rfc, "guard": correct, "native": wrong, "hash": wrong}
    labels = {edit: "retained" if edit in correct else "low_coverage" for edit in rfc}
    assert (
        summarize([measure("planted", alignment, choices, labels)])["status"] == "PASS"
    )

    choices["guard"] = wrong
    labels = {edit: "retained" if edit in wrong else "low_coverage" for edit in rfc}
    failed = summarize([measure("planted", alignment, choices, labels)])
    assert failed["status"] == "FAIL"
    assert failed["criteria"]["direction_matched"]
    assert not failed["criteria"]["retains_three_helpful"]
