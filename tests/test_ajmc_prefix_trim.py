import pytest

from validation.ajmc_prefix_trim import last_lexical, trim


def test_matching_left_flank_can_retain_the_whole_multiword_name():
    line = "the celebrated John Smith, who"
    end = line.index(",")
    start, stop = trim("he knew the celebrated ", line, 0, end)
    assert (start, stop) == (15, end)
    assert line[start:stop] == "John Smith"
    start, stop = last_lexical(line, 0, end)
    assert line[start:stop] == "Smith"


def test_longest_token_suffix_wins_when_words_repeat():
    line = "very very very John"
    assert trim("He was very very ", line, 0, len(line)) == (10, len(line))
    assert trim("He was very much very ", line, 0, len(line)) == (5, len(line))


@pytest.mark.parametrize(
    "before",
    ["he knew the celebrated ", "He knew A Celebrated ", "celebrated indeed ", ""],
)
def test_near_or_nonadjacent_match_leaves_the_interval(before):
    line = "a celebrated John Smith"
    assert trim(before, line, 0, len(line)) == (0, len(line))


def test_matching_suffix_can_remove_a_true_name_prefix_when_context_repeats():
    line = "John Smith"
    assert trim("He said John ", line, 0, len(line)) == (5, len(line))


def test_punctuation_and_candidate_end_remain_at_original_offsets():
    line = "  before: ‘John Smith.’ spoke"
    lo, hi = 2, line.index(" spoke")
    start, end = trim("He said before:", line, lo, hi)
    assert line[start:end] == "‘John Smith.’"
    start, end = last_lexical(line, lo, hi)
    assert line[start:end] == "Smith.’"


def test_prefix_without_a_lexical_token_does_not_count_as_evidence():
    line = "‘John Smith"
    assert trim("He said ‘", line, 0, len(line)) == (0, len(line))


def test_suffix_that_would_remove_every_lexical_token_is_rejected():
    line = "John."
    assert trim("He said John.", line, 0, len(line)) == (0, len(line))
    assert last_lexical("?!", 0, 2) == (0, 2)


@pytest.mark.parametrize(
    "lo,hi", [(0, 0), (0, 30), (-1, 9), (1, 9), (0, 7), (False, 9)]
)
def test_interval_must_be_nonempty_in_range_and_token_aligned(lo, hi):
    for project in (lambda line, lo, hi: trim("", line, lo, hi), last_lexical):
        with pytest.raises(ValueError):
            project("John Doe.", lo, hi)
