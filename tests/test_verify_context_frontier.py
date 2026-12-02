from collections import Counter
from copy import deepcopy
from itertools import combinations

import pytest
from verify_context_frontier import check_report, file_costs, recover_distribution


def test_atom_distribution_matches_manual_directional_choices():
    raw = (
        b"[OCR_toInput]ab!c d!ef!gh!i j\n"
        b"[OCR_aligned]a@b!c d!e@f!g@h!i j\n"
        b"[GS_aligned]a b!c@d!e f!g@h!i j\n"
    )
    left = file_costs(raw, [(1, False), (4, True), (8, False), (11, False), (14, True)])
    right = file_costs(
        b"[OCR_toInput]uv\n[OCR_aligned]u@v\n[GS_aligned]u v\n", [(1, False)]
    )
    result, method = recover_distribution([left, right], (2, 1), 1)
    assert method == "atom_factors"
    assert result["copy_distance"] == 4
    assert result["subset_count"] == 12
    expected = Counter(
        4 + sum(insertions) + delete
        for insertions in combinations((-1, -1, 1, -1), 2)
        for delete in (-1, 1)
    )
    assert result["distance_counts"] == [
        {"distance": cost, "subsets": count} for cost, count in sorted(expected.items())
    ]
    assert result["best_distance"] == 1
    assert result["beat_copy"] == 9


def test_readable_nonadditivity_uses_joint_member_coefficients():
    raw = b"[OCR_toInput]abc\n[OCR_aligned]abc\n[GS_aligned]@ @\n"
    left = file_costs(raw, [(1, False), (2, False)])
    right = file_costs(
        b"[OCR_toInput]xy\n[OCR_aligned]x@y\n[GS_aligned]x y\n", [(1, False)]
    )
    result, method = recover_distribution([left, right], (2, 0), 5)
    assert left[2] == 1
    assert method == "member_coefficients"
    assert result["distance_counts"] == [
        {"distance": 3, "subsets": 2},
        {"distance": 5, "subsets": 1},
    ]
    assert result["better_than_guard"] == 2
    assert result["beat_copy"] == 2


def test_corrupt_counts_and_unattained_selected_cost_fail():
    raw = b"[OCR_toInput]ab\n[OCR_aligned]a@b\n[GS_aligned]a b\n"
    cost = file_costs(raw, [(1, False)])
    original, _ = recover_distribution([cost], (1, 0), 0)
    broken = deepcopy(original)
    broken["distance_counts"][0]["subsets"] += 1
    with pytest.raises(ValueError, match="report differs"):
        check_report(broken, original)
    with pytest.raises(ValueError, match="achieved cost"):
        recover_distribution([cost], (1, 0), 2)
    with pytest.raises(ValueError, match="Invalid frozen proposal"):
        file_costs(raw, [(1, True)])
    with pytest.raises(ValueError, match="resource bound"):
        file_costs(raw, [(1, False)] * 13)
