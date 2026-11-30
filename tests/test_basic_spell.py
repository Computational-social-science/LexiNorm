import os
import subprocess
import sys
from pathlib import Path

import pytest

from spelling_checker import SpellingChecker
from spelling_checker.build_dictionary import build_symspell_dictionary
from spelling_checker.improve_dictionary import improve_dictionary
from spelling_checker.sample_data import generate_all


@pytest.fixture
def historical_data(tmp_path):
    (tmp_path / "improved_symspell_dict.txt").write_text(
        "government|1000\ncity|1000\nopen|1000\n"
        "united|100000\nstates|100000\nstats|1\nUnited States|1000000\nunused|0\n",
        encoding="utf-8",
    )
    (tmp_path / "improved_bigram_dict.txt").write_text(
        "united states|1000000\n", encoding="utf-8"
    )
    (tmp_path / "whitelist.txt").write_text("oepn\n", encoding="utf-8")
    return tmp_path


def test_sample_data_generation(tmp_path, monkeypatch):
    monkeypatch.setenv("SPELLING_DATA_DIR", str(tmp_path))
    files = generate_all()
    assert {"csv", "existing", "whitelist"} <= files.keys()
    assert all(Path(path).is_file() for path in files.values())


def test_dictionary_builders_preserve_input_and_legacy_formats(tmp_path):
    csv = tmp_path / "vocab.csv"
    csv_content = (
        "lemma,frequency_decimal\n"
        "government,0.5\ngovernment,0.25\nUnited States,0.125\n"
    )
    csv.write_text(csv_content, encoding="utf-8")
    existing = tmp_path / "existing.txt"
    existing.write_text("united 10\nstates 10\n", encoding="utf-8")

    simple = tmp_path / "simple.txt"
    build_symspell_dictionary(str(csv), str(simple), scale_factor=1000)
    assert simple.read_text(encoding="utf-8").splitlines() == ["government 750"]

    unigram = tmp_path / "improved_symspell_dict.txt"
    bigram = tmp_path / "improved_bigram_dict.txt"
    improve_dictionary(str(csv), str(existing), str(unigram), str(bigram))
    assert "government|750000000" in unigram.read_text(encoding="utf-8").splitlines()
    assert (
        "United States|125000000000" in bigram.read_text(encoding="utf-8").splitlines()
    )
    assert csv.read_text(encoding="utf-8") == csv_content


def test_dictionary_builders_reject_overlapping_paths(tmp_path):
    csv = tmp_path / "vocab.csv"
    csv_content = "lemma,frequency_decimal\ngovernment,0.5\n"
    csv.write_text(csv_content, encoding="utf-8")
    existing = tmp_path / "existing.txt"
    existing.write_text("government 10\n", encoding="utf-8")
    output = tmp_path / "shared.txt"

    with pytest.raises(ValueError):
        build_symspell_dictionary(str(csv), str(csv))
    with pytest.raises(ValueError):
        improve_dictionary(str(csv), str(existing), str(output), str(output))

    assert csv.read_text(encoding="utf-8") == csv_content
    assert not output.exists()


def test_english_checker_operates_without_local_data(monkeypatch):
    monkeypatch.delenv("SPELLING_DATA_DIR", raising=False)
    checker = SpellingChecker()
    assert checker.correct_text("Goverment, official.") == "Government, official."
    assert checker.correct_text("") == ""


def test_historical_dictionaries_are_read_only(historical_data):
    before = {path.name: path.read_bytes() for path in historical_data.iterdir()}
    checker = SpellingChecker(data_dir=historical_data)
    original = "United Stats!\tGoverment, iPhone, oepn.\r\n  city.  "
    corrected = "United States!\tGovernment, iPhone, oepn.\r\n  city.  "
    assert checker.correct_text(original) == corrected
    assert {
        path.name: path.read_bytes() for path in historical_data.iterdir()
    } == before


def test_three_word_phrase_keeps_horizontal_whitespace(historical_data):
    unigram = historical_data / "improved_symspell_dict.txt"
    with unigram.open("a", encoding="utf-8") as stream:
        stream.write("high|1000\ncourt|1000\nschool|1000\nscool|1\n")
    bigram = historical_data / "improved_bigram_dict.txt"
    with bigram.open("a", encoding="utf-8") as stream:
        stream.write("high court school|1000000\n")

    checker = SpellingChecker(data_dir=historical_data)
    assert checker.correct_text("High\tCourt Scool!") == "High\tCourt School!"
    assert checker.correct_text("High Court\nScool!") == "High Court\nScool!"


def test_preserves_identifiers_and_surrounding_text(historical_data):
    checker = SpellingChecker(data_dir=historical_data)
    original = "Goverment https://goverment.example/a user@goverment.example 🤝"
    corrected = "Government https://goverment.example/a user@goverment.example 🤝"
    assert checker.correct_text(original) == corrected


def run_module(text, data_dir, cwd):
    return subprocess.run(
        [sys.executable, "-m", "spelling_checker", text],
        cwd=cwd,
        env={**os.environ, "SPELLING_DATA_DIR": str(data_dir)},
        capture_output=True,
        text=True,
        check=False,
    )


def test_cli_accepts_historical_environment_override(historical_data):
    result = run_module("Goverment!", historical_data, historical_data)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "Government!"


def test_cli_fails_for_missing_explicit_dictionary_without_writing(tmp_path):
    absent = tmp_path / "absent"
    result = run_module("Goverment!", absent, tmp_path)
    assert result.returncode != 0
    assert "improved_symspell_dict.txt" in result.stderr
    assert not absent.exists()


def test_cli_fails_for_malformed_explicit_dictionary(historical_data):
    dictionary = historical_data / "improved_symspell_dict.txt"
    dictionary.write_text("government|1000\ninvalid line\n", encoding="utf-8")
    result = run_module("Goverment!", historical_data, historical_data)
    assert result.returncode != 0
    assert "improved_symspell_dict.txt" in result.stderr
    assert dictionary.read_text(encoding="utf-8") == "government|1000\ninvalid line\n"
