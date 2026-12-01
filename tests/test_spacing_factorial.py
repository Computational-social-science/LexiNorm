import importlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def runner(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "validation"))
    return importlib.import_module("lexinorm_spacing_factorial")


@pytest.fixture
def planted(tmp_path, monkeypatch, runner):
    (tmp_path / "improved_symspell_dict.txt").write_text(
        "the|1000\nalpha|100\nomega|100\nwork|100\nworkshop|100\n"
        "xxx|100\nalphaomegaxxx|100\n",
        encoding="utf-8",
    )
    (tmp_path / "improved_bigram_dict.txt").write_text(
        "the work|100\n", encoding="utf-8"
    )
    rows = [
        ("Teh alphaomega; work shop.", "Teh alpha omega; workshop.", "file"),
        (
            "alphaomega xxx; work\tshop; work  shop; work\u00a0shop; "
            "AlphaOmega; https://example.org/alphaomega",
            "alphaomega xxx; work\tshop; work  shop; work\u00a0shop; "
            "AlphaOmega; https://example.org/alphaomega",
            "file",
        ),
    ]
    prior = [
        {
            "row": index,
            "input_sha256": runner.acl.sha(
                json.dumps(row, separators=(",", ":"), ensure_ascii=False).encode()
            ),
            "outputs": {
                "unique": (
                    ["The alpha omega; workshop."] * 2 if index == 0 else list(row[:2])
                )
            },
        }
        for index, row in enumerate(rows)
    ]
    # Substitute only the synthetic reservation and validation witnesses.
    # The runner still instantiates both real checkers against these dictionaries.
    monkeypatch.setattr(runner, "validate_environment", lambda _: ({}, {}))
    monkeypatch.setattr(runner.acl, "inputs", lambda _: rows)
    prior_path = tmp_path / "prior.json"
    raw = json.dumps(prior).encode()
    prior_path.write_bytes(raw)
    monkeypatch.setattr(runner, "PRIOR_TRACE_SHA256", runner.acl.sha(raw))
    args = SimpleNamespace(
        acl_dir=tmp_path,
        data_dir=tmp_path,
        prior_trace=prior_path,
        trace=tmp_path / "trace.json",
    )
    return args, rows, prior


def test_four_arms_and_private_trace(runner, planted):
    args, rows, _ = planted
    checker = runner.SpellingChecker(
        args.data_dir, split_policy="unique", **runner.FLAGS
    )
    overlap = rows[1][0]
    assert list(checker._join_candidates(overlap)) == [(0, 14, "alphaomegaxxx")]
    assert list(checker._split_candidates(overlap)) == [(0, 10, "alpha omega")]
    assert runner.run(args) == {
        "rows": 2,
        "trace_sha256": runner.acl.sha(args.trace.read_bytes()),
    }
    trace = json.loads(args.trace.read_bytes())
    corrupt, clean, _ = rows[0]
    assert trace["rows"][0] == {
        "index": 0,
        "source": "file",
        "corrupt": {
            "input": corrupt,
            "noop": corrupt,
            "spelling": "The alphaomega; work shop.",
            "boundary": clean,
            "combined": "The alpha omega; workshop.",
            "edits": [[4, 14, "alpha omega"], [16, 25, "workshop"]],
        },
        "clean": {
            "input": clean,
            "noop": clean,
            "spelling": "The alpha omega; workshop.",
            "boundary": clean,
            "combined": "The alpha omega; workshop.",
            "edits": [],
        },
    }
    for side in ("corrupt", "clean"):
        line = trace["rows"][1][side]
        assert all(
            line[arm] == rows[1][0]
            for arm in ("noop", "spelling", "boundary", "combined")
        )
        assert line["edits"] == []
    with pytest.raises(ValueError, match="path already exists"):
        runner.run(args)


def test_boundary_projection_retains_exact_case_and_original_offsets(runner):
    text = "AbCd x\u00a0y\tZ  z"
    result, edits = runner.apply_boundary_edits(text, {0: (4, "ab cd"), 9: (13, "zz")})
    assert result == "Ab Cd x\u00a0y\tZz"
    assert edits == [[0, 4, "Ab Cd"], [9, 13, "Zz"]]


@pytest.mark.parametrize(
    "decisions, error",
    [
        ({0: (3, "ab\t"), 2: (5, "cd")}, "offsets"),
        ({0: (5, "ax cd")}, "non-space character"),
        ({0: (5, "ab cd")}, "non-space character"),
        ({0: (5, "ab\u00a0cd")}, "non-space character"),
    ],
)
def test_invalid_boundary_edits_fail_closed(runner, decisions, error):
    with pytest.raises(ValueError, match=error):
        runner.apply_boundary_edits("Ab\tCd", decisions)


@pytest.mark.parametrize("side_index, side", [(0, "corrupt"), (1, "clean")])
def test_direct_combined_equality_for_both_sides(runner, planted, side_index, side):
    args, rows, prior = planted
    prior[0]["outputs"]["unique"][side_index] = rows[0][side_index]
    with pytest.raises(ValueError, match=rf"row 0 \({side}\)"):
        runner.build_trace(rows, args.data_dir, prior_outputs=prior)


def test_frozen_prior_and_row_checks_prevent_writing(runner, planted):
    args, _, prior = planted
    prior[0]["row"] = 1
    raw = json.dumps(prior).encode()
    args.prior_trace.write_bytes(raw)
    with pytest.raises(ValueError, match="SHA-256"):
        runner.run(args)
    assert not args.trace.exists()
    # Re-pin the wrong bytes to exercise alignment independently of hashing.
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(runner, "PRIOR_TRACE_SHA256", runner.acl.sha(raw))
        with pytest.raises(ValueError, match="trace input differs at row 0"):
            runner.run(args)
    assert not args.trace.exists()
