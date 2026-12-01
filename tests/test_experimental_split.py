"""Check the opt-in split using synthetic dictionary entries and offsets."""

import json

import pytest

from spelling_checker import DictionaryError, SpellingChecker
from spelling_checker import checker as checker_module
from spelling_checker.boundary_context import build_boundary_context
from spelling_checker.main import main

UNIGRAM = "improved_symspell_dict.txt"
BIGRAM = "improved_bigram_dict.txt"


@pytest.fixture
def split_data(tmp_path, monkeypatch):
    monkeypatch.delenv("LEXINORM_DATA_DIR", raising=False)
    monkeypatch.delenv("SPELLING_DATA_DIR", raising=False)
    terms = (
        "blue",
        "berry",
        "and",
        "blueberryand",
        "hidden",
        "words",
        "red",
        "wood",
        "notebook",
        "note",
        "book",
        "abcd",
        "abcde",
        "efghi",
        "fghi",
    )
    (tmp_path / UNIGRAM).write_text(
        "".join(f"{term}|100\n" for term in terms), encoding="utf-8"
    )
    (tmp_path / "whitelist.txt").write_text("hiddenwords\n", encoding="utf-8")
    return tmp_path


def test_opt_in_split_uses_original_offsets_and_preserves_layout(split_data):
    text = "🙂\tblueberry!\r\nand  blueberry."
    base = SpellingChecker(split_data)
    active = SpellingChecker(split_data, experimental_split=True)
    assert list(base._split_candidates(text)) == []
    assert list(active._split_candidates(text)) == [
        (2, 11, "blue berry"),
        (19, 28, "blue berry"),
    ]
    assert base.correct_text(text) != active.correct_text(text)
    assert active.correct_text(text) == "🙂\tblue berry!\r\nand  blue berry."


@pytest.mark.parametrize(
    "text",
    [
        "Blueberry",
        "blueBerry",
        "blueberry1",
        "blueberry_",
        "blueberry’text",
        "blueberry\u0301",
        "\u0301blueberry",
        "hiddenwords",
        "https://example.test/blueberry",
        "user@blueberry.test",
        "note\tbook",
        "notebook",
        "redwood",
    ],
)
def test_ineligible_spans_keep_base_behavior(split_data, text):
    base = SpellingChecker(split_data)
    active = SpellingChecker(split_data, experimental_split=True)
    assert list(active._split_candidates(text)) == []
    assert active.correct_text(text) == base.correct_text(text)


def test_multiple_eligible_splits_are_auditable_and_abstain(split_data):
    active = SpellingChecker(split_data, experimental_split=True)
    base = SpellingChecker(split_data)
    text = "abcdefghi"
    assert list(active._split_candidates(text)) == [
        (0, 9, "abcd efghi"),
        (0, 9, "abcde fghi"),
    ]
    assert active.correct_text(text) == base.correct_text(text)


def test_join_and_split_arbitrate_overlap_with_original_protection(split_data):
    (split_data / BIGRAM).write_text("blue berry|100\n", encoding="utf-8")
    text = "blueberry and"
    base = SpellingChecker(split_data)
    join = SpellingChecker(split_data, experimental_join=True)
    both = SpellingChecker(split_data, experimental_join=True, experimental_split=True)
    assert list(both._join_candidates(text)) == [(0, 13, "blueberryand")]
    assert list(both._split_candidates(text)) == [(0, 9, "blue berry")]
    assert join.correct_text(text) == "blueberryand"
    assert both.correct_text(text) == base.correct_text(text)
    assert both._correct(text, protected=[(10, 13)]) == "blue berry and"
    assert both._correct(text, protected=[(0, 9)]) == text
    # Disjoint joins and splits may both be accepted in one pass.
    assert both.correct_text("blueberry, blue berryand") == "blue berry, blueberryand"


def test_custom_unigram_required_and_missing_bigram_allowed(split_data):
    with pytest.raises(DictionaryError, match="experimental split requires"):
        SpellingChecker(experimental_split=True)
    assert (
        SpellingChecker(split_data, experimental_split=True).correct_text("blueberry")
        == "blue berry"
    )
    (split_data / UNIGRAM).write_text("blue|invalid\n", encoding="utf-8")
    with pytest.raises(DictionaryError, match="nonnegative count"):
        SpellingChecker(split_data, experimental_split=True)


def test_cli_flags_are_composable_and_basic_only(split_data, capsys):
    (split_data / BIGRAM).write_text("blue berry|100\n", encoding="utf-8")
    assert (
        main(["--data-dir", str(split_data), "--experimental-split", "blueberry"]) == 0
    )
    assert capsys.readouterr().out == "blue berry\n"
    assert (
        main(
            [
                "--data-dir",
                str(split_data),
                "--experimental-join",
                "--experimental-split",
                "blueberry, blue berryand",
            ]
        )
        == 0
    )
    assert capsys.readouterr().out == "blue berry, blueberryand\n"
    with pytest.raises(SystemExit) as exc:
        main(["--mode", "intelligent", "--experimental-split", "blueberry"])
    assert exc.value.code == 2
    assert "--experimental-split requires --mode basic" in capsys.readouterr().err


def test_compound_guard_uses_exact_membership_only_when_selected(
    split_data, monkeypatch
):
    loads = []

    def known_words():
        loads.append(True)
        return frozenset({"blueberry", "noteblueberries"})

    monkeypatch.setattr(checker_module, "_bundled_words", known_words)
    legacy = SpellingChecker(split_data, experimental_split=True)
    phrase = SpellingChecker(
        split_data, experimental_split=True, split_policy="positive-phrase"
    )
    assert not loads
    guard = SpellingChecker(
        split_data, experimental_split=True, split_policy="compound-guard"
    )
    assert loads == [True]
    assert list(guard._split_candidates("blueberry")) == [(0, 9, "blue berry")]
    assert legacy.correct_text("blueberry") == "blue berry"
    assert guard.correct_text("blueberry") == phrase.correct_text("blueberry")
    assert guard.correct_text("blueberry") != "blue berry"
    assert guard.correct_text("noteberry") == "note berry"


def test_real_bundled_word_vetoes_split(split_data):
    legacy = SpellingChecker(split_data, experimental_split=True)
    guard = SpellingChecker(
        split_data, experimental_split=True, split_policy="compound-guard"
    )
    assert legacy.correct_text("blueberry") == "blue berry"
    assert guard.correct_text("blueberry") == SpellingChecker(split_data).correct_text(
        "blueberry"
    )


def test_positive_phrase_requires_an_exact_positive_bigram(split_data):
    (split_data / BIGRAM).write_text(
        "blue berry|1\nnote berry|0\nblue note berry|10\n", encoding="utf-8"
    )
    phrase = SpellingChecker(
        split_data, experimental_split=True, split_policy="positive-phrase"
    )
    basic = SpellingChecker(split_data)
    assert phrase.correct_text("blueberry") == "blue berry"
    assert phrase.correct_text("noteberry") == basic.correct_text("noteberry")
    assert phrase.correct_text("berryblue") == basic.correct_text("berryblue")


@pytest.mark.parametrize("policy", ["compound-guard", "positive-phrase"])
def test_split_guards_never_unlock_an_ambiguous_split_or_overlapping_join(
    split_data, monkeypatch, policy
):
    monkeypatch.setattr(
        checker_module, "_bundled_words", lambda: frozenset({"blueberry"})
    )
    (split_data / BIGRAM).write_text("abcd efghi|10\n", encoding="utf-8")
    guarded = SpellingChecker(
        split_data, experimental_split=True, experimental_join=True, split_policy=policy
    )
    for text in ("abcdefghi", "blueberry and"):
        assert guarded._nonoverlapping_boundary_edits(text, []) == {}


def test_split_policy_cli_and_api_validate_options(split_data, capsys):
    with pytest.raises(ValueError, match="split_policy must be one of"):
        SpellingChecker(split_data, experimental_split=True, split_policy="invalid")
    with pytest.raises(ValueError, match="requires experimental_split=True"):
        SpellingChecker(split_data, split_policy="positive-phrase")
    with pytest.raises(SystemExit) as exc:
        main(["--split-policy", "positive-phrase", "blueberry"])
    assert exc.value.code == 2
    assert "requires --experimental-split" in capsys.readouterr().err
    assert (
        main(
            [
                "--data-dir",
                str(split_data),
                "--experimental-split",
                "--split-policy",
                "compound-guard",
                "blueberry",
            ]
        )
        == 0
    )
    assert capsys.readouterr().out.strip() == SpellingChecker(split_data).correct_text(
        "blueberry"
    )


@pytest.fixture
def context_index(split_data):
    corpus = split_data / "context.jsonl"
    corpus.write_text(
        "".join(
            json.dumps({"id": str(index), "text": text}) + "\n"
            for index, text in enumerate(
                ("Note blueberry and red.", "note blueberry and wood.")
            )
        ),
        encoding="utf-8",
    )
    index_path = split_data / "context.sqlite3"
    build_boundary_context(corpus, index_path)
    return index_path


def test_context_guard_checks_original_offsets_and_abstains_without_evidence(
    split_data, context_index
):
    guarded = SpellingChecker(
        split_data,
        experimental_split=True,
        split_policy="context-guard",
        context_index=context_index,
    )
    text = "🙂\tNote\tblueberry!\r\nnote, blueberry."
    assert list(guarded._split_candidates(text)) == [
        (7, 16, "blue berry"),
        (25, 34, "blue berry"),
    ]
    assert guarded.correct_text(text) == "🙂\tNote\tblueberry!\r\nnote, blue berry."


def test_context_veto_preserves_join_and_split_arbitration(split_data, context_index):
    (split_data / BIGRAM).write_text("blue berry|100\n", encoding="utf-8")
    guarded = SpellingChecker(
        split_data,
        experimental_join=True,
        experimental_split=True,
        split_policy="context-guard",
        context_index=str(context_index),
    )
    assert guarded._nonoverlapping_boundary_edits("blueberry and", []) == {}
    assert guarded._nonoverlapping_boundary_edits("abcdefghi", []) == {}
    text = "note blueberry, blue berryand"
    assert guarded.correct_text(text) == "note blueberry, blueberryand"


def test_context_index_is_opened_only_for_context_guard(split_data, monkeypatch):
    def unexpected_index_load(path):
        pytest.fail(f"Unexpected context index load: {path}")

    monkeypatch.setattr(checker_module, "BoundaryContext", unexpected_index_load)
    SpellingChecker(split_data)
    for policy in ("unique", "compound-guard", "positive-phrase"):
        SpellingChecker(split_data, experimental_split=True, split_policy=policy)
        with pytest.raises(ValueError, match="context_index requires split_policy"):
            SpellingChecker(
                split_data,
                experimental_split=True,
                split_policy=policy,
                context_index=split_data / "missing.sqlite3",
            )


def test_context_guard_cli_and_api_validate_options(split_data, context_index, capsys):
    with pytest.raises(ValueError, match="experimental_split=True"):
        SpellingChecker(
            split_data, split_policy="context-guard", context_index=context_index
        )
    with pytest.raises(ValueError, match="context-guard requires context_index"):
        SpellingChecker(
            split_data, experimental_split=True, split_policy="context-guard"
        )

    options = ["--data-dir", str(split_data), "--experimental-split"]
    policy = ["--split-policy", "context-guard"]
    index = ["--context-index", str(context_index)]
    for invalid, message in (
        (policy, "requires --experimental-split"),
        (options + policy, "requires --context-index"),
        (options + index, "requires --split-policy context-guard"),
        (["--mode", "intelligent"] + options + policy + index, "requires --mode basic"),
    ):
        with pytest.raises(SystemExit) as exc:
            main([*invalid, "blueberry"])
        assert exc.value.code == 2
        assert message in capsys.readouterr().err

    assert main([*options, *policy, *index, "note blueberry"]) == 0
    assert capsys.readouterr().out == "note blueberry\n"
    assert main([*options, *policy, *index, "blueberry"]) == 0
    assert capsys.readouterr().out == "blue berry\n"

    missing = split_data / "missing.sqlite3"
    with pytest.raises(SystemExit) as exc:
        main([*options, *policy, "--context-index", str(missing), "blueberry"])
    assert exc.value.code == 2
    assert str(missing) in capsys.readouterr().err
    assert not missing.exists()
