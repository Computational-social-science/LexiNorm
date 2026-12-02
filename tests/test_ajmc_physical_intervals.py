from validation.ajmc_physical_intervals import recount


def mention(start, observed, manual, kind="pers"):
    return {
        "page": "work_0001",
        "type": kind,
        "observed": observed,
        "correct": {
            "status": "unique",
            "reading": manual,
            "candidates": [{"line": "work_0001_2", "start": start, "end": start + 4}],
        },
        "wrong": {"status": "no_match"},
    }


def test_duplicate_occurrences_collapse_but_preserve_outcome():
    rows = [
        mention(4, "Name", "Name"),
        mention(4, "Name", "Name"),
        mention(12, "Nmae", "Name", "work"),
    ]
    result = recount(rows, lambda value: {"Name": "Name", "Nmae": "Name"}[value])
    assert result["occurrences"] == 3
    assert result["counts"] == {
        "physical_intervals": 2,
        "repeated_physical_intervals": 1,
        "conflicting_intervals": 0,
        "consistent_intervals": 2,
        "clean_preserved": 1,
        "clean_damaged": 0,
        "different_repaired": 1,
        "different_unchanged": 0,
        "different_changed_inexact": 0,
    }
    assert result["by_type"]["pers"]["clean_preserved"] == 1
    assert result["by_type"]["work"]["different_repaired"] == 1


def test_same_line_different_offsets_remain_distinct():
    a = mention(4, "Name", "Name")
    b = mention(8, "Name", "Name")
    result = recount([a, b], lambda value: value)
    assert result["counts"]["physical_intervals"] == 2
    assert result["counts"].get("repeated_physical_intervals", 0) == 0


def test_disagreeing_triplets_are_counted_and_excluded():
    rows = [
        mention(4, "Name", "Name"),
        mention(4, "Nmae", "Name"),
        mention(12, "Name", "Name"),
    ]
    result = recount(rows, lambda value: value)
    assert result["counts"]["physical_intervals"] == 2
    assert result["counts"]["repeated_physical_intervals"] == 1
    assert result["counts"]["conflicting_intervals"] == 1
    assert result["counts"]["consistent_intervals"] == 1
    assert result["counts"]["clean_preserved"] == 1


def test_manual_and_checker_must_both_match_for_repair():
    rows = [mention(4, "Nmae", "Name")]
    result = recount(rows, lambda _value: "Near")
    assert result["counts"].get("different_repaired", 0) == 0
    assert result["counts"]["different_changed_inexact"] == 1
