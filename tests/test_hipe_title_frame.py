import json

import pytest

from validation import hipe_title_frame as frame

ITEM = "sn10000000-1801-01-01-a-i1"
TITLE = "sn10000000"
DATE = "1801-01-01"
FIRST = "freshly harvested apricots delight guests"
SECOND = "retired musicians composed another sonata"
THIRD = "winter sunlight brightened mountain ridges"
ARTICLE = f"{FIRST} {SECOND} {THIRD}"


def rows(tags):
    return [f"hidden\t{tag}" + "\t_" * 8 for tag in tags]


def test_frame_reserves_titles_before_testing_their_first_qualifying_item():
    sample = [
        ("sn83030483-1801-01-01-a-i1", rows(["B-pers"] * 9)),
        ("nonloc-1801-01-01-a-i1", rows(["B-pers"] * 9)),
        (ITEM, rows(["B-pers"])),
        ("sn20000000-1801-01-01-a-i1", rows(["B-pers"] * 2)),
        ("sn30000000-1801-01-01-a-i1", rows(["B-pers"] * 4)),
        (
            ITEM + "2",
            rows(["B-loc", "B-pers", "I-pers", "O"] + ["B-pers"] * 8),
        ),
        (ITEM + "3", rows(["B-pers"] * 3)),
    ]
    result = frame.title_frame(sample)
    assert result["selected_title_ids"] == [TITLE, "sn20000000"]
    assert result["total_items"] == 7
    assert result["excluded_items"] == {
        "gazette": 1,
        "identifier_outside_loc_format": 1,
    }
    first, second, third = result["titles"]
    selected = first["selected"]
    assert selected["document"] == 5
    assert selected["cap_omitted"] == 1
    assert len(selected["mentions"]) == 8
    assert selected["mentions"][0] == {"mention": 1, "start": 1, "end": 3}
    assert second["reserved"] and second["selected"] is None
    assert not third["reserved"] and third["selected"] is None
    assert "hidden" not in json.dumps(result)


def test_fifth_page_can_win_and_second_exclusive_page_vetoes_it():
    pages = dict.fromkeys(("1", "2", "3", "4", "5"), "unrelated")
    pages["5"] = ARTICLE
    assert frame.compare(ARTICLE, pages)["candidate_page"] == "5"
    pages["4"] = "enormous trees grow around buildings"
    mixed = frame.compare(f'{ARTICLE} {pages["4"]}', pages)
    assert mixed["status"] == "CONFLICTING_PAGES"
    assert mixed["candidate_page"] is None
    pages["4"] = ARTICLE
    shared = frame.compare(ARTICLE, pages)
    assert shared["status"] == "INSUFFICIENT_BLOCKS"
    assert shared["shared"] == 3


def write_loc(tmp_path, count):
    files = []
    for number in range(1, count + 1):
        segment = f"/folder/scan{number}.xml"
        files.append(
            [
                {
                    "mimetype": "image/jp2",
                    "url": f"https://tile.loc.gov/folder/scan{number}.jp2",
                    "width": 5,
                    "height": 6,
                },
                {
                    "mimetype": "text/plain",
                    "fulltext_service": f"https://tile.loc.gov/text?segment={segment}",
                },
            ]
        )
        contents = {segment: {"full_text": ARTICLE if number == 5 else "unrelated"}}
        (tmp_path / f"{number}.json").write_text(json.dumps(contents))
    metadata = {
        "item": {"number_lccn": [TITLE], "number_edition": ["1"], "date": DATE},
        "resources": [{"files": files}],
    }
    (tmp_path / "issue.json").write_text(json.dumps(metadata))


def test_run_link_preserves_missing_fifth_page_and_rejects_wrong_page(
    monkeypatch, tmp_path
):
    article_rows = [f"{token}\tB-pers" + "\t_" * 8 for token in ARTICLE.split()]
    monkeypatch.setattr(frame.issue, "check_blob", lambda _: None)
    monkeypatch.setattr(frame.issue, "documents", lambda _: [(ITEM, article_rows)])
    write_loc(tmp_path, 5)
    linked = frame.run_link(b"", ITEM, tmp_path)
    assert linked["status"] == "LINKED"
    assert linked["candidate_page"] == "5"
    assert len(linked["pages"]) == 5
    assert linked["pages"][4]["ocr_sha256"]
    (tmp_path / "5.json").unlink()
    missing = frame.run_link(b"", ITEM, tmp_path)
    assert missing["status"] == "MISSING_PAGE"
    assert missing["candidate_page"] is None
    assert missing["pages"][4]["ocr_sha256"] is None
    (tmp_path / "5.json").write_bytes((tmp_path / "4.json").read_bytes())
    with pytest.raises(ValueError, match="bound page"):
        frame.run_link(b"", ITEM, tmp_path)
