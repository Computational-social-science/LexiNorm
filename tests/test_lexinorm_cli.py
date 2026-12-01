"""Exercise both installed launchers and the data directory precedence."""

import os
import shutil
import subprocess
import sys
from pathlib import Path
from sysconfig import get_path

import pytest

from spelling_checker import SpellingChecker
from spelling_checker.config import selected_data_dir

COMMANDS = ("lexinorm", "spelling-checker")
DICTIONARY = "improved_symspell_dict.txt"


@pytest.fixture(autouse=True)
def clean_data_settings(monkeypatch):
    for key in ("LEXINORM_DATA_DIR", "SPELLING_DATA_DIR"):
        monkeypatch.delenv(key, raising=False)


def test_data_dir_precedence(monkeypatch, tmp_path):
    legacy, current, explicit = (tmp_path / name for name in ("old", "new", "cli"))
    assert selected_data_dir() is None
    monkeypatch.setenv("SPELLING_DATA_DIR", str(legacy))
    assert selected_data_dir() == legacy
    monkeypatch.setenv("LEXINORM_DATA_DIR", str(current))
    assert selected_data_dir() == current
    assert selected_data_dir(explicit) == explicit
    monkeypatch.setenv("LEXINORM_DATA_DIR", "")
    assert selected_data_dir() == legacy
    monkeypatch.setenv("SPELLING_DATA_DIR", "")
    assert selected_data_dir() is None
    assert not any(path.exists() for path in (legacy, current, explicit))


def _dictionary(tmp_path, name, term):
    directory = tmp_path / name
    directory.mkdir()
    (directory / DICTIONARY).write_text(f"{term}|1000\n", encoding="utf-8")
    return directory


def _run(command, tmp_path, *args, **env):
    launcher = shutil.which(command, path=get_path("scripts"))
    assert (
        launcher is not None
    ), f"console command missing from installed package: {command}"
    return subprocess.run(
        [launcher, *args],
        cwd=tmp_path,
        env={**os.environ, **env},
        capture_output=True,
        text=True,
        check=False,
    )


def test_console_aliases_emit_the_same_correction(tmp_path):
    current = _dictionary(tmp_path, "new", "government")
    legacy = _dictionary(tmp_path, "old", "goverment")
    data = {"LEXINORM_DATA_DIR": str(current), "SPELLING_DATA_DIR": str(legacy)}
    for command in COMMANDS:
        result = _run(command, tmp_path, "Goverment!", **data)
        assert (result.returncode, result.stdout, result.stderr) == (
            0,
            "Government!\n",
            "",
        )
        explicit = _run(
            command, tmp_path, "--data-dir", str(legacy), "Goverment!", **data
        )
        assert (explicit.returncode, explicit.stdout, explicit.stderr) == (
            0,
            "Goverment!\n",
            "",
        )


def test_console_aliases_fail_on_invalid_preferred_path(tmp_path):
    legacy = _dictionary(tmp_path, "old", "government")
    missing = tmp_path / "missing"
    errors = []
    for command in COMMANDS:
        result = _run(
            command,
            tmp_path,
            "Goverment!",
            LEXINORM_DATA_DIR=str(missing),
            SPELLING_DATA_DIR=str(legacy),
        )
        assert result.returncode == 2
        assert result.stdout == ""
        assert str(missing / DICTIONARY) in result.stderr
        errors.append(result.stderr)
    assert errors[0] == errors[1]
    assert not missing.exists()


def test_api_and_direct_legacy_script_remain_usable(tmp_path, monkeypatch):
    current = _dictionary(tmp_path, "new", "government")
    legacy = _dictionary(tmp_path, "old", "goverment")
    monkeypatch.setenv("LEXINORM_DATA_DIR", str(current))
    assert SpellingChecker().correct_text("Goverment") == "Government"
    assert SpellingChecker(legacy).correct_text("Goverment") == "Goverment"

    script = (
        Path(__file__).resolve().parents[1] / "src" / "spelling_checker" / "main.py"
    )
    result = subprocess.run(
        [sys.executable, str(script), "Goverment!"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert (result.returncode, result.stdout, result.stderr) == (0, "Government!\n", "")
