import importlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def planted(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "validation"))
    runner = importlib.import_module("lexinorm_ranked_gaps")
    (tmp_path / "improved_symspell_dict.txt").write_text(
        "alpha|100\n", encoding="utf-8"
    )
    (tmp_path / "improved_bigram_dict.txt").write_text(
        "the work|100\n", encoding="utf-8"
    )
    (tmp_path / "whitelist.txt").write_text("alpha\n", encoding="utf-8")
    first = ";".join(["a b"] * 20)
    closed = ";".join(["xy"] * 20)
    docs = [first, first.upper().replace(" ", "\t"), closed]
    corpus = tmp_path / "corpus.jsonl"
    raw = "".join(
        json.dumps({"id": str(i), "text": doc}) + "\n" for i, doc in enumerate(docs)
    )
    corpus.write_bytes(raw.encode("utf-8"))
    monkeypatch.setattr(runner, "CORPUS_SHA256", runner.acl.sha(corpus.read_bytes()))
    monkeypatch.setattr(runner, "CORPUS_COUNTS", (3, 2))
    rows = [
        ("ab; x y; https://ab", "a b; xy; https://ab", "s1"),
        ("ab", "ab", "s2"),
        ("uv", "uv", "s3"),
    ]
    rows.extend(("a", "a", f"s{4 + index % 475}") for index in range(497))
    manifest = {"files": {}}
    for column, name in enumerate(("corrupt.txt", "correct.txt", "source_files.txt")):
        raw = "".join(row[column] + "\n" for row in rows).encode("utf-8")
        (tmp_path / name).write_bytes(raw)
        manifest["files"][name] = {"sha256": runner.acl.sha(raw), "bytes": len(raw)}
    reservation = tmp_path / "reservation.json"
    reservation_raw = json.dumps(manifest).encode("utf-8")
    reservation.write_bytes(reservation_raw)
    monkeypatch.setattr(runner.acl, "RESERVATION", reservation)
    monkeypatch.setattr(runner.acl, "RESERVATION_SHA", runner.acl.sha(reservation_raw))
    proposals = {0: [[0, 2, "a b"]], 2: [[0, 2, "u v"]]}
    prior = {
        "version": 1,
        "acl_reservation_sha256_lf": runner.acl.RESERVATION_SHA,
        "rows": [
            {
                "index": index,
                "source": source,
                "corrupt": {"raw": proposals.get(index, [])},
                "clean": {"raw": []},
            }
            for index, (_, _, source) in enumerate(rows)
        ],
    }
    prior_trace = tmp_path / "prior.json"
    prior_trace.write_bytes(json.dumps(prior).encode("utf-8"))
    monkeypatch.setattr(
        runner, "PRIOR_TRACE_SHA256", runner.acl.sha(prior_trace.read_bytes())
    )
    monkeypatch.setattr(runner, "validate_environment", lambda _: ({}, {}))
    args = SimpleNamespace(
        acl_dir=tmp_path,
        corpus=corpus,
        data_dir=tmp_path,
        prior_trace=prior_trace,
        trace=tmp_path / "trace.json",
    )
    return runner, args, (first, closed)


def test_blind_arms_recover_planted_gaps_with_real_model_and_checker(planted):
    runner, args, documents = planted
    assert runner.load_corpus(args.corpus.read_bytes()) == (3, list(documents))
    result = runner.run(args)
    trace_raw = args.trace.read_bytes()
    assert result == {"rows": 500, "trace_sha256": runner.acl.sha(trace_raw)}
    trace = json.loads(trace_raw)
    assert set(trace) == {"version", "corpus_sha256", "rows"}
    assert trace["version"] == 1
    assert trace["corpus_sha256"] == runner.CORPUS_SHA256
    pair, exact, unsupported = trace["rows"][:3]
    assert pair["corrupt"] == {
        "gaps": [[1, False, 3, 20, 0], [5, True, 3, 0, 20]],
        "protected": [[9, 19]],
        "outputs": {
            "per_line": "a b; x y; https://ab",
            "pooled": "a b; xy; https://ab",
            "threshold": "a b; xy; https://ab",
        },
    }
    assert set(pair["clean"]["outputs"].values()) == {"a b; xy; https://ab"}
    for side in ("corrupt", "clean"):
        assert exact[side]["outputs"] == {
            "per_line": "ab",
            "pooled": "ab",
            "threshold": "a b",
        }
        assert unsupported[side]["gaps"] == [[1, False, 0, 0, 0]]
        assert set(unsupported[side]["outputs"].values()) == {"uv"}
        for row in trace["rows"][3:]:
            assert row[side]["gaps"] == []
            assert set(row[side]["outputs"].values()) == {"a"}
    with pytest.raises(ValueError, match="Private trace path already exists"):
        runner.run(args)
    assert args.trace.read_bytes() == trace_raw


@pytest.mark.parametrize("field", ["prior_trace", "corpus"])
def test_rejects_changed_input_digests(planted, field):
    runner, args, _ = planted
    path = getattr(args, field)
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="SHA-256 differs"):
        runner.run(args)
    assert not args.trace.exists()


def test_rejects_changed_acl_input(planted):
    runner, args, _ = planted
    path = args.acl_dir / "corrupt.txt"
    path.write_bytes(path.read_bytes().replace(b"ab;", b"ba;", 1))
    with pytest.raises(ValueError, match="ACL input changed: corrupt.txt"):
        runner.run(args)
    assert not args.trace.exists()


@pytest.mark.parametrize("field", ["version", "reservation", "identity"])
def test_rejects_changed_prior_identity_after_digest_check(planted, monkeypatch, field):
    runner, args, _ = planted
    prior = json.loads(args.prior_trace.read_bytes())
    if field == "version":
        prior["version"] = True
    elif field == "reservation":
        prior["acl_reservation_sha256_lf"] = "wrong"
    else:
        prior["rows"][0]["source"] = "wrong"
    raw = json.dumps(prior).encode("utf-8")
    args.prior_trace.write_bytes(raw)
    monkeypatch.setattr(runner, "PRIOR_TRACE_SHA256", runner.acl.sha(raw))
    with pytest.raises(ValueError, match="Prior trace"):
        runner.run(args)
    assert not args.trace.exists()
