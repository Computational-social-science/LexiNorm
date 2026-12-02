import pytest

from validation.ajmc_context_locator import contexts, contextual_candidates, search_all


def localize(lines, surface="Aristole", before="The reader", after="here agrees today"):
    start = len(before) + 1
    end = start + len(surface)
    return search_all(f"{before} {surface} {after}", start, end, lines)


def test_crossline_localization_ignores_focal_spelling_and_length():
    page = {"work_0001_8": "The reader", "work_0001_9": "  Aristotle here agrees today"}
    result = localize(page)
    assert result == localize(page, surface="Other longer surface")
    assert result["baseline"]["status"] == "no_match"
    assert (
        result["crossline"]
        == result["right_only"]
        == {
            "status": "unique",
            "reading": "Aristotle",
            "candidates": [{"line": "work_0001_9", "start": 2, "end": 11}],
        }
    )


@pytest.mark.parametrize(
    ("page", "right_reading"),
    [
        ({"work_1_9": "Aristotle here agrees today"}, "Aristotle"),
        ({"work_1_7": "reader", "work_1_9": "Other here agrees today"}, "Other"),
        ({"work_2_8": "reader", "work_1_9": "Other here agrees today"}, "Other"),
        ({"work_2_9": "reader", "work_2_8": "Other here agrees today"}, "Other"),
        ({"work_2_8": "teacher", "work_2_9": "Other here agrees today"}, "Other"),
    ],
)
def test_right_only_accepts_wrong_or_missing_previous_line(page, right_reading):
    result = localize(page)
    assert result["crossline"]["status"] == "no_match"
    assert result["right_only"]["reading"] == right_reading


def test_previous_line_must_end_with_the_nearest_source_text_token():
    page = {
        "work_1_8": "The reader speaks }",
        "work_1_9": "Aristotle here agrees today",
        "work_1_10": "The reader )",
        "work_1_11": "Plato here agrees today",
    }
    result = localize(page)
    assert result["right_only"]["status"] == "ambiguous"
    assert result["crossline"]["reading"] == "Plato"


def test_two_crossline_matches_remain_ambiguous():
    page = {
        "work_1_0": "The reader",
        "work_1_1": "Aristotle here agrees today",
        "work_1_2": "The reader",
        "work_1_3": "Plato here agrees today",
    }
    result = localize(page)
    assert result["crossline"] == result["right_only"]
    assert result["crossline"]["status"] == "ambiguous"
    assert result["crossline"]["reading"] is None
    assert len(result["crossline"]["candidates"]) == 2


@pytest.mark.parametrize("second_baseline", [False, True])
def test_prior_unique_and_ambiguous_results_keep_first_refusal(second_baseline):
    page = {
        "work_1_0": "The reader Thomas here agrees today",
        "work_1_1": "The reader",
        "work_1_2": "Aristotle here agrees today",
    }
    if second_baseline:
        page["work_1_3"] = "The reader Plato here agrees today"
    result = localize(page)
    assert result["baseline"]["status"] == (
        "ambiguous" if second_baseline else "unique"
    )
    assert result["baseline"] == result["crossline"] == result["right_only"]


@pytest.mark.parametrize(
    ("manual", "reading"),
    [("A. B.,", "A. B."), ("Abbot . ,", "Abbot"), ("Évrard;", "Évrard")],
)
def test_terminal_period_and_right_anchor_punctuation(manual, reading):
    page = {
        "work_1_8": "said reader ; ”",
        "work_1_9": f" {manual} here, agrees: today",
    }
    result = localize(page, before="The reader ; ”", after=", here ; agrees today")
    assert result["baseline"]["status"] == "insufficient"
    assert result["crossline"]["reading"] == reading


@pytest.mark.parametrize(("size", "expected"), [(8, "unique"), (9, "no_match")])
def test_width_limit_counts_raw_tokens_including_interior_punctuation(size, expected):
    page = {
        "work_1_8": "reader",
        "work_1_9": "A " + "- " * (size - 2) + "B here agrees today",
    }
    assert localize(page)["crossline"]["status"] == expected


@pytest.mark.parametrize(
    ("before", "after"), [("? }", "here agrees today"), ("reader", "here agrees")]
)
def test_fallback_abstains_with_missing_source_context(before, after):
    page = {"work_1_8": "reader", "work_1_9": "Aristotle here agrees today"}
    result = localize(page, before=before, after=after)
    assert {arm["status"] for arm in result.values()} == {"insufficient"}


def test_partial_source_tokens_cannot_define_the_hidden_span():
    passage = "The reader Aristotle here agrees today"
    start = passage.index("ristotle")
    assert contexts(passage, start, start + len("ristotle")) == (None, None)


def test_case_and_unicode_are_compared_exactly():
    page = {"work_1_8": "Reader", "work_1_9": "Évrard Içi agrees today"}
    result = localize(page, after="içi agrees today")
    assert result["right_only"]["status"] == "no_match"
    result = localize(page, after="Içi agrees today")
    assert result["right_only"]["reading"] == "Évrard"
    assert result["crossline"]["status"] == "no_match"


def test_candidate_interface_uses_explicit_line_identity():
    page = {"work_1_9": "A here agrees today", "work_1_08": "reader"}
    context = ("reader", ("here", "agrees", "today"))
    assert contextual_candidates(context, page, require_previous=True) == [
        {"line": "work_1_9", "start": 0, "end": 1},
    ]
    page["work_1_8"] = "also reader"
    with pytest.raises(ValueError, match="Repeated numeric line identifier"):
        contextual_candidates(context, page, require_previous=True)
