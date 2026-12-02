from validation import ajmc_context_study as study
from validation.ajmc_span_locator import HEADER


def test_nearest_wrong_page_never_uses_another_book_or_itself():
    assert study.nearest_controls(
        ["b_0005", "c_0008"], ["b_0006", "b_0004", "b_0005", "d_0008"]
    ) == {"b_0005": "b_0004"}


def test_full_study_finds_one_changed_person_and_rejects_wrong_prior_line():
    words = ["came", "Humm", "said", "on", "Friday"]
    rows = [
        "\t".join([w, "B-pers" if w == "Humm" else "O", *(["_"] * 8)]) for w in words
    ]
    data = "\n".join([HEADER, "# hipe2022:document_id = b_0002", *rows]).encode()
    lines = {
        "b_0002": {"b_0002_0": "He came", "b_0002_1": "Hume said on Friday"},
        "b_0003": {"b_0003_0": "He went", "b_0003_1": "Brown said on Friday"},
    }
    report, records = study.evaluate(data, lines, {"b_0002": "b_0003"})
    assert len(records) == 1
    assert report["total"]["baseline"]["provisional_changed"] == 0
    assert report["comparison"]["crossline"]["added_differing_person_intervals"] == 1
    assert report["comparison"]["right_only"]["unique_wrong_page_delta"] == 1
    assert report["comparison"]["right_only"]["added_differing_person_intervals"] == 0
    assert report["comparison"]["crossline"]["print_review"][0]["line"] == "b_0002_1"
