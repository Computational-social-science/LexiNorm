from zipfile import ZipInfo

import pytest

from validation.bln600_frame import id_matches, inventory, reserve


def entries(short_id):
    files = [
        ZipInfo(f"OCR Text/{short_id}.txt"),
        ZipInfo(f"Ground Truth/{short_id}.txt"),
        ZipInfo(f"Images/{short_id}.jpg"),
    ]
    for item in files:
        item.CRC = 0
    return files


def record(short_id, title="The Chronicle", issue="18510501"):
    return {
        "doc_id": f"BA{short_id}",
        "short_id": short_id,
        "date": issue,
        "publication": title,
    }


def test_exact_inventory_groups_continued_title_in_same_partition():
    first = "1234567890"
    second = "2234567890"
    third = "3234567890"
    groups, integrity = inventory(
        entries(first) + entries(second) + entries(third),
        [
            record(first, "Lloyd&apos;s Weekly London Newspaper"),
            record(second, "Lloyd’s Weekly Newspaper"),
            record(third),
        ],
    )
    assert integrity["dates_shared_across_title_families"] == 1
    assert len(groups) == 2
    family = next(item for item in reserve(groups) if item["paired_excerpts"] == 2)
    assert family["title_date_groups"] == 1
    assert family["title_dates_with_multiple_ids"] == 1
    assert sum(item["partition"] == "holdout" for item in reserve(groups)) == 1
    assert reserve(groups) == reserve(dict(reversed(list(groups.items()))))
    assert id_matches(["https://example.org/ba1234567890"], groups) == 1
    assert id_matches(["https://example.org/zba1234567890"], groups) == 0


def test_duplicate_or_missing_archive_side_excludes_entire_short_id():
    good = "1234567890"
    ambiguous = "2234567890"
    missing = "3234567890"
    groups, integrity = inventory(
        entries(good)
        + entries(ambiguous)
        + [entries(ambiguous)[1]]
        + entries(missing)[:2],
        [record(value) for value in (good, ambiguous, missing)],
    )
    assert next(iter(groups.values()))[0][0] == good
    assert len(next(iter(groups.values()))) == 1
    assert integrity["ambiguous_id_groups"] == 1
    assert integrity["missing_ids_by_side"]["image"] == 1


def test_inconsistent_short_alias_stops_inventory():
    with pytest.raises(ValueError, match="Invalid Gale alias"):
        inventory(
            entries("1234567890"),
            [record("1234567890") | {"doc_id": "BA2234567890"}],
        )
