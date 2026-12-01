"""Check the opt-in join decision on synthetic dictionaries and layout controls."""

import pytest

from spelling_checker import DictionaryError, SpellingChecker
from spelling_checker.main import main

UNIGRAM = "improved_symspell_dict.txt"
BIGRAM = "improved_bigram_dict.txt"


@pytest.fixture
def join_data(tmp_path, monkeypatch):
    monkeypatch.delenv("LEXINORM_DATA_DIR", raising=False)
    monkeypatch.delenv("SPELLING_DATA_DIR", raising=False)
    terms = (
        "a",
        "angry",
        "in",
        "innerr",
        "at",
        "nerrat",
        "lo",
        "lorem",
        "red",
        "bird",
        "redbird",
        "my",
        "myvalue",
        "and",
    )
    (tmp_path / UNIGRAM).write_text(
        "".join(f"{term}|100\n" for term in terms), encoding="utf-8"
    )
    (tmp_path / BIGRAM).write_text("my value|100\n", encoding="utf-8")
    (tmp_path / "whitelist.txt").write_text("lo rem\n", encoding="utf-8")
    return tmp_path


def test_opt_in_joins_original_span_and_preserves_every_other_character(join_data):
    expr = "🙂\ta ngry!\r\nand  a ngry."
    plain = SpellingChecker(join_data)
    active = SpellingChecker(join_data, experimental_join=True)
    assert plain.correct_text(expr) == "🙂\ta angry!\r\nand  a angry."
    assert list(plain._join_candidates(expr)) == []
    assert list(active._join_candidates(expr)) == [
        (2, 8, "angry"),
        (16, 22, "angry"),
    ]
    assert active.correct_text(expr) == "🙂\tangry!\r\nand  angry."


@pytest.mark.parametrize(
    "text",
    [
        "red bird",
        "my value",
        "lo rem",
        "https://a ngry",
        "user@example.a ngry",
        "a  ngry",
        "a\tngry",
        "a\r\nngry",
        "a\u00a0ngry",
        "a, ngry",
        "a-ngry",
        "A ngry",
        "a Ngry",
        "a ngrY",
        "a ng_ry",
        "a ngrý",
        "a ngry\u0301",
    ],
)
def test_ineligible_spans_stay_at_baseline(join_data, text):
    plain = SpellingChecker(join_data)
    active = SpellingChecker(join_data, experimental_join=True)
    assert list(active._join_candidates(text)) == []
    assert active.correct_text(text) == plain.correct_text(text)


def test_overlapping_proposals_abstain_on_both(join_data):
    text = "in nerr at"
    plain = SpellingChecker(join_data)
    active = SpellingChecker(join_data, experimental_join=True)
    assert list(active._join_candidates(text)) == [(0, 7, "innerr"), (3, 10, "nerrat")]
    assert active.correct_text(text) == plain.correct_text(text)


@pytest.mark.parametrize("body", [None, "", "my value|0\n", "my value at|100\n"])
def test_flag_requires_a_loaded_bigram(join_data, body):
    bigrams = join_data / BIGRAM
    if body is None:
        bigrams.unlink()
    else:
        bigrams.write_text(body, encoding="utf-8")
    assert SpellingChecker(join_data).correct_text("angry") == "angry"
    with pytest.raises(DictionaryError, match="experimental join requires"):
        SpellingChecker(join_data, experimental_join=True)


def test_flag_requires_custom_dictionaries(join_data):
    with pytest.raises(DictionaryError, match="requires custom"):
        SpellingChecker(experimental_join=True)


def test_basic_flag_and_intelligent_rejection(join_data, capsys):
    assert main(["--experimental-join", "--data-dir", str(join_data), "a ngry"]) == 0
    assert capsys.readouterr().out == "angry\n"
    with pytest.raises(SystemExit) as error:
        main(["--experimental-join", "--mode", "intelligent", "a ngry"])
    assert error.value.code == 2
    assert "--experimental-join requires --mode basic" in capsys.readouterr().err
