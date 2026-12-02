from spelling_checker import SpellingChecker
from validation.ajmc_entity_checker import score


def case(observed, reference, wrong="no_match"):
    return {
        "page": "work_0001",
        "observed": observed,
        "correct": {"status": "unique", "reading": reference},
        "wrong": {"status": wrong},
    }


def test_real_checker_repair_harm_and_exclusion(tmp_path):
    (tmp_path / "improved_symspell_dict.txt").write_text("government|1000\ncity|1000\n")
    (tmp_path / "improved_bigram_dict.txt").write_text("the city|1000\n")
    (tmp_path / "whitelist.txt").write_text("")
    checker = SpellingChecker(tmp_path)
    rows = [
        case("Goverment", "Government"),
        case("Goverment", "Goverment"),
        case("City", "City"),
        case("Goverment", "Government", "unique"),
    ]
    result = score(rows, checker.correct_text)
    assert result["status"] == "FAIL"
    assert result["initially_exact"] == 2 and result["initially_different"] == 1
    assert (
        result["counts"]["exact_damaged"] == result["counts"]["different_repaired"] == 1
    )
    assert score([rows[0], rows[2]], checker.correct_text)["status"] == "PASS"
    assert score([rows[3]], checker.correct_text)["status"] == "INDETERMINATE"
