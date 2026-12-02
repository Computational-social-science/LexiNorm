from copy import deepcopy

import pytest

from validation.ajmc_context_audit import audit_arms, independent_arms
from validation.ajmc_context_locator import search_all

PASSAGE = "A citation: Fer. Adelph., Book 4"
START = PASSAGE.index("Fer.")
END = START + len("Fer.")
LINES = {
    "book_0001_1": "preceding quotation citation:",
    "book_0001_2": "  Ter. Adelph., Book 4",
    "book_0001_3": "another example",
    "book_0001_4": "Bogus Adelph., Book 4",
}


def test_independent_previous_line_discriminates_identical_right_triples():
    outcomes = independent_arms(PASSAGE, START, END, LINES)
    assert outcomes == {
        "baseline": {"status": "no_match", "candidates": [], "reading": None},
        "crossline": {
            "status": "unique",
            "candidates": [{"line": "book_0001_2", "start": 2, "end": 6}],
            "reading": "Ter.",
        },
        "right_only": {
            "status": "ambiguous",
            "candidates": [
                {"line": "book_0001_2", "start": 2, "end": 6},
                {"line": "book_0001_4", "start": 0, "end": 5},
            ],
            "reading": None,
        },
    }
    assert audit_arms(PASSAGE, START, END, LINES, outcomes) == outcomes


@pytest.mark.parametrize(
    "mutation", ["coordinate", "lost candidate", "reading", "type"]
)
def test_comparison_rejects_candidate_or_reading_mutations(mutation):
    altered = deepcopy(independent_arms(PASSAGE, START, END, LINES))
    if mutation == "coordinate":
        altered["crossline"]["candidates"][0]["end"] = 5
    elif mutation == "lost candidate":
        altered["right_only"]["candidates"].pop()
    elif mutation == "reading":
        altered["crossline"]["reading"] = "Fer."
    else:
        altered["right_only"]["candidates"][1]["start"] = False
    with pytest.raises(ValueError, match="recount differs"):
        audit_arms(PASSAGE, START, END, LINES, altered)


def test_comparison_rejects_a_missing_arm():
    altered = independent_arms(PASSAGE, START, END, LINES)
    del altered["baseline"]
    with pytest.raises(ValueError, match="Missing or unexpected"):
        audit_arms(PASSAGE, START, END, LINES, altered)


def test_source_token_boundary_required_and_numeric_gaps_break_support():
    lines = {"book_0001_0": LINES["book_0001_1"], "book_0001_2": LINES["book_0001_2"]}
    outcomes = independent_arms(PASSAGE, START, END, lines)
    assert outcomes["crossline"]["status"] == "no_match"
    assert outcomes["right_only"]["status"] == "unique"
    partial = independent_arms(PASSAGE, START + 1, END, lines)
    assert {item["status"] for item in partial.values()} == {"insufficient"}


def test_unverifiable_wrong_page_does_not_supply_preceding_line_support():
    lines = {"other_0079_1": LINES["book_0001_1"], "other_0080_2": LINES["book_0001_2"]}
    outcomes = independent_arms(PASSAGE, START, END, lines)
    assert outcomes["crossline"]["status"] == "no_match"
    assert outcomes["right_only"]["status"] == "unique"


@pytest.mark.parametrize("copies,status", [(1, "unique"), (2, "ambiguous")])
def test_same_line_success_or_ambiguity_protects_the_baseline(copies, status):
    lines = {
        **LINES,
        **{f"book_0001_{i+5}": PASSAGE for i in range(copies)},
    }
    outcomes = independent_arms(PASSAGE, START, END, lines)
    assert outcomes["baseline"]["status"] == status
    assert outcomes["crossline"] == outcomes["right_only"] == outcomes["baseline"]


def test_abbreviation_period_counts_toward_maximum_raw_span_width():
    lines = {
        "book_0001_1": "citation:",
        "book_0001_2": "( A . B . C X. Adelph., Book 4",
        "book_0001_3": "citation:",
        "book_0001_4": "( A . B . C D X. Adelph., Book 4",
    }
    outcomes = independent_arms(PASSAGE, START, END, lines)
    assert outcomes["crossline"]["reading"] == "( A . B . C X."
    assert outcomes["right_only"] == outcomes["crossline"]


@pytest.mark.parametrize(
    "page",
    [
        LINES,
        {**LINES, "unindexed": "Bogus Adelph., Book 4"},
        {"book_0001_1": "citation", "book_0001_3": '"(αὖ.) Adelph., Book 4'},
        {**LINES, "book_0001_9": PASSAGE},
    ],
)
def test_audit_accepts_instrument_on_contrasting_line_layouts(page):
    production = search_all(PASSAGE, START, END, page)
    assert audit_arms(PASSAGE, START, END, page, production) == production
