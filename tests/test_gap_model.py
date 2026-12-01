from fractions import Fraction

import pytest

from spelling_checker.gap_model import (
    Gap,
    GapModel,
    ScoredGap,
    apply_gaps,
    eligible_gaps,
)


def _score(model, text, offset):
    return {score.offset: score for score in model.rank(text)}[offset]


def test_eligible_gaps_use_source_character_offsets():
    text = "éAB cD!ef  gh\tij\u00a0KL\nmn\r\nZ"
    assert list(eligible_gaps(text)) == [
        Gap(2, False),
        Gap(3, True),
        Gap(5, False),
        Gap(8, False),
        Gap(12, False),
        Gap(15, False),
        Gap(18, False),
        Gap(21, False),
    ]


@pytest.mark.parametrize("span", [(1, 2), (2, 3), (3, 4)])
def test_protects_either_neighbor_or_the_observed_space(span):
    assert Gap(2, True) not in list(eligible_gaps("ab cd", [span]))
    with pytest.raises(ValueError, match="Ineligible gap"):
        apply_gaps("ab cd", [Gap(2, True)], [span])


def test_overlapping_unsorted_spans_exclude_url_and_allow_adjacent_punctuation():
    text = "ab!https://example.com?cd"
    url_start, url_end = text.index("https"), text.index("?")
    spans = [(url_start + 3, url_end), (url_start, url_start + 5), (0, 0)]
    expected = [Gap(1, False), Gap(len(text) - 1, False)]
    assert list(eligible_gaps(text, spans)) == expected
    assert [score.gap for score in GapModel.fit([]).rank(text, spans)] == expected
    assert apply_gaps(text, reversed(expected), spans) == "a b!https://example.com?c d"


def test_half_open_spans_allow_gaps_next_to_but_outside_a_span():
    text = "abcdef"
    assert list(eligible_gaps(text, [(2, 4)])) == [Gap(1, False), Gap(5, False)]
    assert list(eligible_gaps(text, [(1, 1)])) == list(eligible_gaps(text))
    with pytest.raises(ValueError, match="Invalid protected span"):
        list(eligible_gaps(text, [(-1, 2)]))


def test_protection_preserves_scores_and_offsets_of_surviving_gaps():
    model = GapModel.fit(["abc def"] * 18)
    all_scores = model.rank("abcdef")
    assert all_scores[0].offset == 3 and all_scores[0].high_confidence
    assert model.rank("abcdef", [(0, 1)]) == [
        score for score in all_scores if score.offset != 1
    ]


def test_fit_pools_repeated_occurrences_and_normalizes_ascii_case():
    model = GapModel.fit(iter(["Ab CD!ab cd"] * 9 + ["aBcD"] * 2))
    closed = _score(model, "ABCD", 2)
    opened = _score(model, "aB cD", 2)
    assert (closed.radius, closed.present_count, closed.absent_count) == (3, 18, 2)
    assert closed.support == 20
    assert closed.odds == Fraction(19, 3)
    assert opened.odds == Fraction(3, 19)


@pytest.mark.parametrize(
    ("training", "expected_radius", "present", "absent"),
    [
        (["xabCdy"] * 8 + ["tab cdz"] * 18, 3, 0, 8),
        (["xabCdy"] * 7 + ["tab cdz"], 2, 1, 7),
        (["xabCdy"] * 7 + ["eb cf"], 1, 1, 7),
        (["xabCdy"] * 7, 0, 0, 0),
    ],
)
def test_uses_widest_context_with_eight_observations(
    training, expected_radius, present, absent
):
    result = _score(GapModel.fit(training), "xabCdy", 3)
    assert (result.radius, result.present_count, result.absent_count) == (
        expected_radius,
        present,
        absent,
    )
    if expected_radius == 0:
        assert result.odds == Fraction(1)
        assert not result.high_confidence


def test_padding_respects_each_chain_end_and_string_boundary():
    model = GapModel.fit(iter(["U v\nZ y"] * 8))
    for text in ("uv", "(uv)", "uv\tzy", "éuv  zy"):
        result = _score(model, text, text.index("v"))
        assert result.radius == 3 and result.present_count == 8
    for text in ("uvzy", "uv zy", "xyuv"):
        result = _score(model, text, text.index("v"))
        assert result.radius == 1 and result.present_count == 8


@pytest.mark.parametrize("observations", [17, 18])
@pytest.mark.parametrize("present", [False, True])
def test_high_confidence_is_inclusive_exactly_at_19(observations, present):
    observed, opposite = ("a b", "ab") if present else ("ab", "a b")
    result = _score(GapModel.fit([opposite] * observations), observed, 1)
    assert result.odds == Fraction(observations + 1)
    assert result.high_confidence is (observations == 18)


def test_rank_key_breaks_ties_by_support_radius_row_and_offset():
    ordered = [
        (ScoredGap(Gap(9, False), 1, 8, 0), 9),
        (ScoredGap(Gap(9, False), 3, 11, 3), 0),
        (ScoredGap(Gap(9, False), 2, 11, 3), 0),
        (ScoredGap(Gap(0, False), 2, 11, 3), 1),
        (ScoredGap(Gap(1, False), 2, 11, 3), 1),
        (ScoredGap(Gap(0, False), 3, 8, 2), 0),
    ]
    assert (
        sorted(reversed(ordered), key=lambda item: item[0].rank_key(item[1])) == ordered
    )
    assert [score.gap for score in GapModel.fit([]).rank("AB!cd")] == [
        Gap(1, False),
        Gap(4, False),
    ]


def test_apply_gaps_uses_original_offsets_and_preserves_other_characters():
    text = "🐈 AB cd\tEF  GH!"
    assert apply_gaps(text, [Gap(6, False), Gap(4, True), Gap(3, False)]) == (
        "🐈 A Bc d\tEF  GH!"
    )
    assert apply_gaps(text, []) == text


@pytest.mark.parametrize(
    "gaps", [[Gap(1, False)] * 2, [Gap(2, False)], [Gap(0, False)], [Gap(3, False)]]
)
def test_apply_gaps_rejects_duplicate_stale_and_ineligible_offsets(gaps):
    with pytest.raises(ValueError):
        apply_gaps("ab cd", gaps)
