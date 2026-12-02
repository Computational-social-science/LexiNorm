import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "validation"))
import commit_oracle as oracle  # noqa: E402


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "repo"
    r.mkdir()
    oracle.git(r, "init", "-b", "main")
    oracle.git(r, "config", "user.name", "Fixture")
    oracle.git(r, "config", "user.email", "fixture@example.invalid")
    oracle.git(r, "config", "core.autocrlf", "false")
    return r


def snapshot(repo, value):
    (repo / "sample.py").write_bytes(value)
    oracle.git(repo, "add", ".")
    oracle.git(repo, "commit", "--allow-empty", "-qm", "record")
    return oracle.git(repo, "rev-parse", "HEAD").decode().strip()


@pytest.mark.parametrize(
    "closed,split,kind", [(True, True, "SPLIT"), (False, False, "MERGE")]
)
def test_exact_change_survives_twenty_commits_but_ci_can_ignore_spacing(
    repo, closed, split, kind
):
    base = b"# Now test the fastpath filter.\n"
    other = base.replace(b"fastpath", b"fast path")
    a, b = (base if closed else other), (other if split else base)
    snapshot(repo, a)
    fixed = snapshot(repo, b)
    assert not oracle.repair(repo, fixed, fixed)["survival"]["qualified"]
    for _ in range(20):
        tip = snapshot(repo, b)
    evidence = oracle.repair(repo, fixed, tip)
    assert evidence["direction"] == kind and evidence["syntax"] == "python-comment"
    assert evidence["survival"] == {
        "subsequent_commits": 20,
        "distinct_blobs": 1,
        "six_calendar_months": False,
        "qualified": True,
    }
    assert compile(a, "a.py", "exec").co_code == compile(b, "b.py", "exec").co_code
    snapshot(repo, a)
    restored = snapshot(repo, b)
    with pytest.raises(ValueError, match="ceased"):
        oracle.repair(repo, fixed, restored)


def test_collateral_files_and_nonprose_fail(repo):
    snapshot(repo, b"x = 1\n# The file is off line now.\n")
    (repo / "extra.txt").write_text("other edit")
    child = snapshot(repo, b"x = 1\n# The file is offline now.\n")
    with pytest.raises(ValueError, match="multiple paths"):
        oracle.repair(repo, child, child)
    for example in (b'helper("fastpath")\n', b"fastpath = 1\n"):
        assert (
            oracle.prose_kind("module.py", example, example.index(b"fastpath") + 4)
            is None
        )
    assignment = b"# result = fastpath + other\n"
    assert (
        oracle.prose_kind("module.py", assignment, assignment.index(b"fastpath") + 4)
        is None
    )
    error = b'raise RuntimeError("the fastpath is closed")\n'
    assert (
        oracle.prose_kind("module.py", error, error.index(b"fastpath") + 4)
        == "python-exception-message"
    )


def test_known_diagnostic_assertion_distinguishes_the_two_forms():
    expected = "the file is offline"
    for literal, should_pass in [("off line", False), ("offline", True)]:
        fixture = f'raise ValueError("the file is {literal}")'
        with pytest.raises(ValueError) as raised:
            exec(compile(fixture, "planted.py", "exec"), {})
        assert (str(raised.value) == expected) is should_pass


def test_keep_rejects_shallow_history(repo, tmp_path):
    raw = b"# Read the fastpath description.\n"
    snapshot(repo, raw)
    tip = snapshot(repo, raw)
    shallow = tmp_path / "shallow"
    oracle.git(
        tmp_path, "clone", "--quiet", "--depth", "1", repo.as_uri(), str(shallow)
    )
    with pytest.raises(ValueError, match="Incomplete ancestry"):
        oracle.keep(shallow, tip, "sample.py", 1, "fast", "path", tmp_path / "unused")


@pytest.mark.parametrize(
    "name,positive,negative",
    [
        ("doc.md", b"The fastpath is ready.\n", b"Run `fastpath` now.\n"),
        ("doc.rst", b"The fastpath is ready.\n", b"::\n\n    fastpath\n"),
    ],
)
def test_document_parser(name, positive, negative):
    pytest.importorskip("markdown_it" if name.endswith(".md") else "docutils")
    assert oracle.prose_kind(name, positive, positive.index(b"fastpath") + 4)
    assert not oracle.prose_kind(name, negative, negative.index(b"fastpath") + 4)


def test_keep_checks_merged_ancestry_and_custom_vocabulary(repo, tmp_path):
    raw = b"# Use the fastpath in this program.\n"
    tip = snapshot(repo, raw)
    vocab = tmp_path / "vocab"
    vocab.write_bytes(b"fast|10\npath|5\n")
    assert (
        oracle.keep(repo, tip, "sample.py", 1, "fast", "path", vocab)[
            "reachable_commits"
        ]
        == 1
    )
    oracle.git(repo, "checkout", "-qb", "side")
    snapshot(repo, raw.replace(b"fastpath", b"FAST PATH"))
    snapshot(repo, raw)
    oracle.git(repo, "checkout", "-q", "main")
    oracle.git(repo, "merge", "--no-ff", "-qm", "merge side", "side")
    tip = oracle.git(repo, "rev-parse", "HEAD").decode().strip()
    with pytest.raises(ValueError, match="closed-to-open"):
        oracle.keep(repo, tip, "sample.py", 1, "fast", "path", vocab)


def test_ci_must_bind_repository_revision_event_job_and_test_step():
    owner = {"full_name": "org/repo"}
    done = {"head_sha": "a" * 40, "status": "completed", "conclusion": "success"}
    run = {
        **done,
        "id": 11,
        "event": "push",
        "head_repository": owner,
        "repository": owner,
    }
    steps = [
        {**done, "name": "Install test dependencies"},
        {**done, "name": "Run pytest"},
    ]
    job = {**done, "run_id": 11, "steps": steps}

    def classify(r, j):
        return oracle.tested_push("org/repo", "a" * 40, r, j)

    assert classify(run, job) == ["Run pytest"]
    for bad in (
        {"event": "pull_request"},
        {"head_sha": "b" * 40},
        {"head_repository": {"full_name": "other/fork"}},
        {"conclusion": "failure"},
    ):
        assert not classify(run | bad, job)
    assert not classify(run, job | {"run_id": 8})
    assert not classify(run, job | {"steps": steps[:1]})
    assert not classify(
        run, job | {"steps": [{**done, "name": "Run test data cleanup"}]}
    )
