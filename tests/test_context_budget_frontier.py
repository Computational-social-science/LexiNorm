from collections import Counter

import pytest
from context_budget_frontier import convolve, distribution, member_costs


def aligned(ocr, observed, gold):
    return f"[OCR_toInput]{ocr}\n[OCR_aligned]{observed}\n[GS_aligned]{gold}\n".encode()


def test_whole_file_cost_preserves_nonadditive_effects():
    table = member_costs(aligned("aba", "aba", "@ @"), [(1, False), (2, False)])
    assert table == {(0, 0, 3): 1, (1, 0, 3): 2, (2, 0, 4): 1}


def test_direction_budget_counts_distinct_subsets_across_files():
    good = member_costs(aligned("ab", "a@b", "a b"), [(1, False)])
    bad = member_costs(aligned("cd", "cd", "cd"), [(1, False)])
    merge = member_costs(aligned("x y", "x y", "x@y"), [(1, True)])
    result = distribution(convolve([good, bad, merge]), (1, 1), (2, 1), 2, 1, 0)
    assert result["distance_counts"] == [
        {"distance": 0, "subsets": 1},
        {"distance": 2, "subsets": 1},
    ]
    assert result["all_budgets_subset_count"] == 8
    assert result["beat_copy"] == result["worse_than_guard"] == 1
    assert result["better_than_guard"] == 0


def test_wrong_amount_and_unattainable_guard_rejected():
    table = Counter({(0, 0, 0): 1, (1, 0, 1): 1})
    for edited, reported in ((table, 2), (table + table, 1)):
        with pytest.raises(ValueError, match="Subset count"):
            distribution(edited, (1, 0), (1, 0), 0, 1, reported)


def test_abstention_masks_and_resource_limits():
    raw = aligned("ab", "a@b", "a#b")
    assert member_costs(raw, []) == {(0, 0, 0): 1}
    with pytest.raises(ValueError, match="outside the readable"):
        member_costs(raw, [(1, False)])
    with pytest.raises(ValueError, match="budget exceeded"):
        member_costs(raw, [(1, False)] * 13)
