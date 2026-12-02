from itertools import product

import pytest
from verify_icdar_readable_distance import ARMS, distance, member_metrics


def full_matrix(left, right):
    matrix = [[i + j for j in range(len(right) + 1)] for i in range(len(left) + 1)]
    for i, a in enumerate(left, 1):
        for j, b in enumerate(right, 1):
            matrix[i][j] = min(
                matrix[i - 1][j] + 1,
                matrix[i][j - 1] + 1,
                matrix[i - 1][j - 1] + (a != b),
            )
    return matrix[-1][-1]


def test_distance_matches_full_matrix_exhaustively_on_short_unicode_inputs():
    strings = ["".join(s) for n in range(5) for s in product("aé ", repeat=n)]
    for left in strings:
        for right in strings:
            assert distance(left, right) == full_matrix(left, right)


def test_independent_projection_masks_cross_run_and_measures_damage_and_gain():
    raw = (
        b"[OCR_toInput]ab!c d!ef!gh\n"
        b"[OCR_aligned]a@b!c d!e@f!g@h\n"
        b"[GS_aligned]a b!c@d!e@f!g#h\n"
    )
    choices = dict.fromkeys(ARMS, [])
    choices["rfc"] = [[1, False], [4, True], [8, False], [11, False]]
    row, isolated, _ = member_metrics(raw, choices)
    assert row["readable_runs"] == 2
    assert row["rfc_isolated"] == {
        "scorable": {"improves": 2, "worsens": 1, "unchanged": 0, "masked": 0},
        "unscorable": {"improves": 0, "worsens": 0, "unchanged": 0, "masked": 1},
    }
    assert (
        isolated
        == row["arms"]["copy"]["distance"] - row["arms"]["rfc"]["distance"]
        == 1
    )


def test_neutral_singletons_can_have_joint_harm():
    raw = b"[OCR_toInput]abc\n[OCR_aligned]abc\n[GS_aligned]@ @\n"
    choices = dict.fromkeys(ARMS, [])
    choices["rfc"] = [[1, False], [2, False]]
    row, isolated, _ = member_metrics(raw, choices)
    assert row["marker_free"]
    assert isolated == 0
    assert row["rfc_isolated"]["unscorable"]["unchanged"] == 2
    assert row["arms"]["copy"]["distance"] == 3
    assert row["arms"]["rfc"]["distance"] == 4
    choices["rfc"] = [[1, True]]
    with pytest.raises(ValueError, match="stale"):
        member_metrics(raw, choices)


def test_invalid_original_roundtrip_fails():
    raw = b"[OCR_toInput]a b\n[OCR_aligned]a@b\n[GS_aligned]a b\n"
    with pytest.raises(ValueError, match="OCR/alignment"):
        member_metrics(raw, dict.fromkeys(ARMS, []))
