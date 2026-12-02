import pytest
from verify_icdar_endorsement import gap_reference, pooled, scored_member

RAW = (
    b"\xef\xbb\xbf[OCR_toInput] ab!c d!ef!g h!ij  \r\n"
    b"[OCR_aligned] a@b!c d!e@f!g h!i@j  \r\n"
    b"[ GS_aligned] a b!c@d!e@f!g h!i#j  "
)


def test_scorable_pairs_and_unscorable_shared_issue():
    _, gaps = gap_reference(RAW)
    unrestricted = [[2, False], [5, True], [9, False], [12, True], [16, False]]
    member = scored_member(
        gaps,
        {
            "copy": [],
            "unrestricted": unrestricted,
            "rfc": [[2, False], [5, True], [16, False]],
            "local": [[2, False], [12, True], [16, False]],
            "allocation": [[2, False], [12, True], [16, False]],
        },
    )
    prior = {"eligible_subset_totals": member["arms"]["unrestricted"]}
    output, sensitivity = pooled([member], prior)
    assert output["status"] == "PASS"
    assert output["arms"]["rfc"]["directions"]["insert_space"]["sensitivity_net"] == [
        0,
        2,
    ]
    assert sensitivity == {"local": [2, 2], "allocation": [2, 2]}
    assert (
        output["arms"]["copy"]["directions"]["insert_space"]["conditional_precision"]
        is None
    )


def test_bad_roundtrip_bad_coordinates_and_zero_issuance():
    with pytest.raises(ValueError, match="literal source"):
        gap_reference(RAW.replace(b"c d!", b"cd!", 1))
    _, gaps = gap_reference(RAW)
    with pytest.raises(ValueError, match="stale"):
        scored_member(gaps, {"copy": [], "unrestricted": [[2, True]], "rfc": []})
    with pytest.raises(ValueError, match="duplicate"):
        scored_member(
            gaps, {"copy": [], "unrestricted": [[2, False], [2, False]], "rfc": []}
        )
    member = scored_member(gaps, {"copy": [], "unrestricted": [[2, False]], "rfc": []})
    result, bounds = pooled(
        [member], {"eligible_subset_totals": member["arms"]["unrestricted"]}
    )
    assert result["status"] == "INDETERMINATE"
    assert result["criteria"]["greater_net_than_local"] is None
    assert bounds == {}


def test_unique_unscorable_widens_paired_bounds():
    _, gaps = gap_reference(RAW)
    member = scored_member(
        gaps,
        {
            "copy": [],
            "unrestricted": [[2, False], [5, True], [9, False], [16, False]],
            "rfc": [[2, False], [5, True]],
            "local": [[9, False], [16, False]],
            "allocation": [[9, False], [16, False]],
        },
    )
    _, sensitivity = pooled(
        [member], {"eligible_subset_totals": member["arms"]["unrestricted"]}
    )
    assert sensitivity == {"local": [2, 4], "allocation": [2, 4]}
