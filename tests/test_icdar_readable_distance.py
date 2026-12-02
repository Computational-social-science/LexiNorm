from itertools import product

import pytest
from icdar_readable_distance import ARMS, distance, measure_member, summarize
from lexinorm_icdar_gaps import parse_alignment


def member(ocr, aligned, reference, edits, controls=()):
    raw = f"[OCR_toInput]{ocr}\n[OCR_aligned]{aligned}\n[GS_aligned]{reference}\n"
    choices = dict.fromkeys(ARMS, [])
    choices["rfc"] = list(edits)
    choices["local"] = choices["allocation"] = list(controls)
    return measure_member("fixture", parse_alignment(raw.encode()), choices)


def test_exact_distance_small_exhaustive():
    def oracle(left, right):
        previous = list(range(len(right) + 1))
        for i, char in enumerate(left, 1):
            current = [i]
            for j, other in enumerate(right, 1):
                current.append(
                    min(
                        previous[j] + 1,
                        current[-1] + 1,
                        previous[j - 1] + (char != other),
                    )
                )
            previous = current
        return previous[-1]

    strings = ["".join(word) for k in range(4) for word in product("a b", repeat=k)]
    for left, right in product(strings, repeat=2):
        assert distance(left, right) == oracle(left, right)
    assert distance("Line Ç", "line c") == 2


def test_aligned_flank_mismatch_can_improve_readable_distance():
    scored = member("ab.cd", "a@b.cd", "x b.cd", [(1, False)], [(4, False)])
    assert scored["arms"]["copy"]["distance"] == 2
    assert scored["arms"]["rfc"]["distance"] == 1
    assert scored["arms"]["local"]["distance"] == 3
    assert scored["rfc_isolated"]["unscorable"]["improves"] == 1
    report = summarize([scored])
    assert report["status"] == "PASS"
    assert (
        report["readable_reference_chars"] == report["marker_free_reference_chars"] == 6
    )
    assert report["contrasts"]["copy"]["distance_reduction"] == 1
    assert report["contrasts"]["local"]["distance_reduction"] == 2


def test_marker_blocks_crossing_toggle_but_keeps_later_original_offsets():
    scored = member("ab c de", "a@b c de", "a#b@c de", [(1, False), (2, True)])
    assert not scored["marker_free"]
    assert scored["readable_runs"] == 2
    assert scored["arms"]["rfc"]["edits"] == {
        "insert_space": {"kept": 0, "excluded": 1},
        "delete_space": {"kept": 1, "excluded": 0},
    }
    assert scored["rfc_isolated"]["scorable"]["improves"] == 1
    assert scored["rfc_isolated"]["unscorable"]["masked"] == 1
    assert summarize([scored])["marker_free_members"] == 0


def test_joint_effect_is_not_forced_to_equal_isolated_effects():
    scored = member("aba", "aba", "@ @", [(1, False), (2, False)])
    assert scored["rfc_isolated"]["unscorable"]["unchanged"] == 2
    assert summarize([scored])["contrasts"]["copy"]["distance_reduction"] == -1
    assert summarize([scored])["status"] == "FAIL"


def test_readable_runs_prevent_alignment_from_crossing_a_mask():
    scored = member("xx.aa", "xx.aa", "@@#xx", [])
    assert scored["readable_runs"] == 2
    assert scored["reference_chars"] == 2
    assert scored["arms"]["copy"]["distance"] == 4
    assert distance("xxaa", "xx") == 2


def test_missing_readable_reference_or_zero_readable_issuance_is_indeterminate():
    for scored in (
        member("ab", "a@b", "a#b", [(1, False)]),
        member("ab", "ab", "@@", [(1, False)]),
    ):
        assert summarize([scored])["status"] == "INDETERMINATE"


@pytest.mark.parametrize("edits", [[(1, False), (1, False)], [(1, True)], [(1, 0)]])
def test_invalid_frozen_toggle_rejected(edits):
    with pytest.raises(ValueError, match="Invalid original OCR toggle"):
        member("ab", "ab", "ab", edits)
