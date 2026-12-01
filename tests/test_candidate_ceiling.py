import importlib
import json
from itertools import combinations
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def runner(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "validation"))
    return importlib.import_module("lexinorm_candidate_ceiling")


@pytest.mark.parametrize(
    "text, target, edits, exact",
    [
        ("ab", "ab", [(0, 2, "a b")], True),
        ("ab", "a b", [], False),
        ("ab", "ab", [], True),
        ("a  b", "a b", [(1, 3, " ")], True),
        ("a  b", "a b", [], False),
        ("abcd", "a b cd", [(0, 3, "a bc"), (1, 4, "b cd")], False),
        ("abcd", "ab cd", [(0, 4, "a bcd"), (0, 4, "ab cd")], True),
        ("abcd", "a bc d", [(0, 2, "a b"), (2, 4, "c d")], True),
        ("a\tb", "a b", [], False),
        ("Ab", "a b", [(0, 2, "A b")], False),
        ("ab", "ac", [(0, 2, "a b")], False),
    ],
)
def test_exact_reachability_controls(runner, text, target, edits, exact):
    assert runner.exact_reachable(text, target, edits) is exact


def test_exact_reachability_against_subset_enumeration(runner):
    text = "ab cd  ef"
    edits = [
        (0, 2, "a b"),
        (0, 2, "a  b"),
        (0, 5, "abcd"),
        (3, 5, "c d"),
        (3, 9, "cdef"),
        (5, 7, ""),
        (7, 9, "e f"),
    ]
    possible = set()
    for count in range(len(edits) + 1):
        for selection in combinations(edits, count):
            if all(
                left[1] <= right[0] for left, right in zip(selection, selection[1:])
            ):
                output = text
                for start, end, replacement in reversed(selection):
                    output = output[:start] + replacement + output[end:]
                possible.add(output)
    for target in possible | {"abcdef ", "a bc de f", "ABCDEF", ""}:
        assert runner.exact_reachable(text, target, edits) == (target in possible)


@pytest.fixture
def planted(tmp_path, monkeypatch, runner):
    (tmp_path / "improved_symspell_dict.txt").write_text(
        "the|100\nalpha|100\nomega|100\nwork|100\nworkshop|100\n"
        "xxx|100\nalphaomegaxxx|100\nabcd|100\nexyzq|100\nabcde|100\nxyzq|100\n",
        encoding="utf-8",
    )
    (tmp_path / "improved_bigram_dict.txt").write_text(
        "the work|100\n", encoding="utf-8"
    )
    rows = [
        ("work shop; alphaomega; abcdexyzq", "workshop; alpha omega; abcde xyzq", "f1"),
        ("alphaomega xxx", "alpha omega xxx", "f2"),
        ("alphaomega; work  shop", "alphaomega; work  shop", "f3"),
    ]
    witnesses = [
        (
            "workshop; alpha omega; abcdexyzq",
            [[0, 9, "workshop"], [11, 21, "alpha omega"]],
        ),
        ("alphaomega xxx", []),
        ("alpha omega; work  shop", [[0, 10, "alpha omega"]]),
    ]
    prior = {"version": 1, "rows": []}
    for index, ((corrupt, clean, source), (boundary, edits)) in enumerate(
        zip(rows, witnesses, strict=True)
    ):
        prior["rows"].append(
            {
                "index": index,
                "source": source,
                "corrupt": {"input": corrupt, "boundary": boundary, "edits": edits},
                "clean": {
                    "input": clean,
                    "boundary": boundary if index == 2 else clean,
                    "edits": edits if index == 2 else [],
                },
            }
        )
    prior_path = tmp_path / "prior.json"
    raw = json.dumps(prior).encode()
    prior_path.write_bytes(raw)
    monkeypatch.setattr(runner, "PRIOR_TRACE_SHA256", runner.acl.sha(raw))
    monkeypatch.setattr(runner, "validate_environment", lambda _: ({}, {}))
    monkeypatch.setattr(runner.acl, "inputs", lambda _: rows)
    args = SimpleNamespace(
        acl_dir=tmp_path,
        data_dir=tmp_path,
        prior_trace=prior_path,
        trace=tmp_path / "trace.json",
    )
    return args, rows, prior


def test_private_trace_with_real_engine_and_planted_dictionary(runner, planted):
    args, rows, _ = planted
    assert runner.run(args) == {
        "rows": len(rows),
        "trace_sha256": runner.acl.sha(args.trace.read_bytes()),
    }
    first, second, third = json.loads(args.trace.read_bytes())["rows"]
    assert first["corrupt"] == {
        "raw": [
            [0, 9, "workshop"],
            [11, 21, "alpha omega"],
            [23, 32, "abcd exyzq"],
            [23, 32, "abcde xyzq"],
        ],
        "selected": [[0, 9, "workshop"], [11, 21, "alpha omega"]],
        "raw_exact": True,
        "selected_exact": False,
        "boundary": "workshop; alpha omega; abcdexyzq",
        "joins": "workshop; alphaomega; abcdexyzq",
        "splits": "work shop; alpha omega; abcdexyzq",
    }
    assert second["corrupt"]["raw"] == [
        [0, 10, "alpha omega"],
        [0, 14, "alphaomegaxxx"],
    ]
    assert second["corrupt"]["selected"] == []
    assert second["corrupt"]["raw_exact"]
    assert not second["corrupt"]["selected_exact"]
    assert third["clean"]["raw_exact"] and third["clean"]["selected_exact"]
    assert third["clean"]["boundary"] != rows[2][1]
    assert third["clean"]["raw"] == [[0, 10, "alpha omega"]]
    with pytest.raises(ValueError, match="path already exists"):
        runner.run(args)


@pytest.mark.parametrize("field, wrong", [("edits", []), ("boundary", "wrong")])
def test_prior_replay_witness_mismatch_blocks_trace(
    runner, planted, monkeypatch, field, wrong
):
    args, _, prior = planted
    prior["rows"][0]["corrupt"][field] = wrong
    raw = json.dumps(prior).encode()
    args.prior_trace.write_bytes(raw)
    with pytest.raises(ValueError, match="trace SHA-256 differs"):
        runner.run(args)
    monkeypatch.setattr(runner, "PRIOR_TRACE_SHA256", runner.acl.sha(raw))
    with pytest.raises(
        ValueError, match=r"boundary replay differs at row 0 \(corrupt\)"
    ):
        runner.run(args)
    assert not args.trace.exists()
