from itertools import repeat

import pytest
from icdar_context_guard import (
    ARMS,
    choose,
    context_reason,
    dictionary_words,
    flank_status,
    hash_key,
    load_dictionary,
    measure,
    summarize,
)
from lexinorm_icdar_gaps import parse_alignment

from spelling_checker.gap_model import Gap, ScoredGap

WORDS = {"a", "word", "two", "good"}


def alignment(text, ocr_aligned, gold):
    return parse_alignment(
        f"[OCR_toInput]{text}\n[OCR_aligned]{ocr_aligned}\n[GS_aligned]{gold}\n".encode()
    )


def test_dictionary_requires_positive_ascii_unigram():
    raw = "WORD|12\na word|11\ntwo|0\ngood|-1\nñandú|8\nstuff|A|5\nYes|1\n"
    assert dictionary_words(raw) == {"word", "yes"}
    with pytest.raises(ValueError, match="SHA-256"):
        load_dictionary(raw.encode())


@pytest.mark.parametrize(
    "text,marker,present,expected",
    (
        ("a (WORD) ab two ?good!", "b", False, "retained"),
        ("a \t (WORD) a b two ?good!", " b", True, "retained"),
        ("a quX ab two g00d", "b", False, "low_coverage"),
        ("good X a ab two Y", "b", False, "low_coverage"),
        ("word ab two good", "b", False, "incomplete"),
        ("a word ab two", "b", False, "incomplete"),
        ("a [word!] A2a/b9x two ¿good?", "/b", False, None),
        ("a [word!] A2ab9x two ¿good?", "b9", False, "retained"),
        ("a ¿word? ab two ¿good?", "b", False, "low_coverage"),
    ),
)
def test_context_uses_outer_fields_without_skipping(text, marker, present, expected):
    gap = Gap(text.index(marker), present)
    if expected is None:
        with pytest.raises(ValueError, match="Invalid original OCR gap"):
            context_reason(text, gap, WORDS)
    else:
        assert context_reason(text, gap, WORDS) == expected


def test_positive_budget_matches_directions_within_original_rfc_proposals():
    texts = ("a word ab two good", "ab", "a word a b two good", "a b")
    gaps = [
        Gap(text.index("b") - present, present)
        for text, present in zip(texts, (False, False, True, True), strict=True)
    ]
    paths = ["r", "s", "t", "u"]
    ranks = [
        [
            (
                ScoredGap(gap, 3, 0, 50 + index)
                if gap.present
                else ScoredGap(gap, 3, 50 + index, 0)
            )
        ]
        for index, gap in enumerate(gaps)
    ]
    policies, reasons = choose(paths, texts, [[g] for g in gaps], ranks, WORDS)
    assert [r[g] for r, g in zip(reasons, gaps, strict=True)] == [
        "retained",
        "incomplete",
        "retained",
        "incomplete",
    ]
    assert [bool(row["guard"]) for row in policies] == [True, False, True, False]
    assert [bool(row["native"]) for row in policies] == [False, True, False, True]
    for pair in ((0, 1), (2, 3)):
        winner = min(pair, key=lambda i: hash_key(paths[i], gaps[i]))
        assert policies[winner]["hash"] == [gaps[winner]]
        assert sum(len(policies[i]["hash"]) for i in pair) == 1


def measured(path, ocr, ocr_aligned, gold, guard=(), controls=(), rfc=()):
    choices = dict(zip(ARMS, ([], rfc, guard, controls, controls), strict=True))
    reasons = {gap: "retained" if gap in guard else "low_coverage" for gap in rfc}
    return measure(path, alignment(ocr, ocr_aligned, gold), choices, reasons)


def test_constructed_guard_passes_and_wrong_choice_fails():
    helpful, harmful = Gap(1, False), Gap(4, False)
    ocr, padded, gold = "ab.cd", "a@b.c@d", "a b.c@d"
    policy = measured(
        "passing", ocr, padded, gold, [helpful], [harmful], [helpful, harmful]
    )
    result = summarize(list(repeat(policy, 3)))
    assert result["status"] == "PASS"
    assert result["guard_isolated"]["improves"] == 3
    assert result["arms"]["guard"]["reduction"] == 3
    assert result["arms"]["guard"]["anchor_gains"] == 3
    assert result["arms"]["native"]["anchor_losses"] == 3

    wrong = measured(
        "failing", ocr, padded, gold, [harmful], [helpful], [helpful, harmful]
    )
    result = summarize(list(repeat(wrong, 3)))
    assert result["status"] == "FAIL"
    assert result["guard_isolated"]["worsens"] == 3

    silent = measured("silent", ocr, padded, gold, rfc=[helpful, harmful])
    result = summarize([silent])
    assert result["status"] == "FAIL"
    assert not result["criteria"]["selective"]


def test_flank_discordance_separate_from_mask_and_anchor_outcomes():
    gap = Gap(1, False)
    member = measured("different", "ab", "a@b", "x b", [gap], [gap], [gap])
    assert member["proxy"]["insert_space"]["retained"]["discordant"] == 1
    assert member["arms"]["guard"]["anchor_unscorable"] == 1
    assert member["guard_isolated"]["improves"] == 1

    member = measured("masked", "ab", "a@b", "a#b", [gap], [gap], [gap])
    assert member["proxy"]["insert_space"]["retained"]["unreadable"] == 1
    assert member["guard_isolated"]["masked"] == 1
    assert summarize([member])["status"] == "INDETERMINATE"
    assert flank_status(alignment("ab", "a@b", "a b"), [0], gap) == "unreadable"
