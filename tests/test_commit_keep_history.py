import stat
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "validation"))
from commit_keep_history import scan_split_history  # noqa: E402
from commit_oracle import git  # noqa: E402


@pytest.fixture
def history(tmp_path):
    git(tmp_path, "init", "-b", "main")
    git(tmp_path, "config", "user.name", "Fixture")
    git(tmp_path, "config", "user.email", "fixture@example.invalid")
    git(tmp_path, "config", "core.autocrlf", "false")
    return tmp_path


def snapshot(repo, **files):
    for name, text in files.items():
        (repo / f"{name}.md").write_bytes(text.encode())
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "record")
    return tip(repo)


def tip(repo):
    return git(repo, "rev-parse", "HEAD").decode().strip()


def scan(repo, **limits):
    return scan_split_history(repo, tip(repo), "fast", "path", **limits)


def test_open_usage_without_closed_removal(history):
    snapshot(history, guide="Use fastpath first.\n", root="The fast path exists.\n")
    snapshot(history, misc="Use a FAST path for this example.\n")
    result = scan(history)
    assert result == {
        "status": "NO_OBSERVED_SPLIT",
        "open_change_commits": 1,
        "reviewed_parent_edges": 1,
        "unrelated_open_edges": 1,
    }


def test_split_then_reversal(history):
    before = snapshot(history, guide="Use fastpath first.\n")
    child = snapshot(history, guide="Use Fast Path first.\n")
    snapshot(history, guide="Use fastpath first.\n")
    result = scan(history)
    assert result["status"] == "POSSIBLE_SPLIT"
    assert result["witness"] == {"parent": before, "child": child}


def test_merge_introduces_open_form(history):
    snapshot(history, guide="Use fastpath first.\n")
    git(history, "checkout", "-qb", "side")
    snapshot(history, side="Independent side edit.\n")
    git(history, "checkout", "-q", "main")
    snapshot(history, main="Independent main edit.\n")
    git(history, "merge", "--no-ff", "--no-commit", "side")
    merge = snapshot(history, guide="Use FAST PATH first.\n")
    assert scan(history)["witness"]["child"] == merge


def test_cross_file_edge_is_conservative(history):
    snapshot(history, guide="Use fastpath first.\n")
    snapshot(history, guide="A removed term.\n", misc="A Fast path across town.\n")
    assert scan(history)["status"] == "POSSIBLE_SPLIT"


def test_lexeme_and_literal_space_boundaries(history):
    snapshot(history, guide="Use my_fastpath first.\n")
    snapshot(history, guide="A removal.\n", misc="fast path, faster; a fast  path.\n")
    assert scan(history)["status"] == "NO_OBSERVED_SPLIT"


def test_shallow_or_exhausted_budget_is_indeterminate(history, tmp_path):
    snapshot(history, guide="Use fastpath first.\n")
    snapshot(history, misc="The fast path.\n")
    snapshot(history, misc="The fast path is near.\n")
    shallow = tmp_path.parent / (tmp_path.name + "-shallow")
    git(tmp_path, "clone", "--quiet", "--depth", "1", tmp_path.as_uri(), str(shallow))
    assert scan(shallow)["reason"] == "Shallow repository"
    result = scan(history, max_open_commits=1)
    assert result["status"] == "INDETERMINATE"
    assert result["open_change_commits"] == 2


def test_missing_blob_is_indeterminate(history):
    snapshot(history, guide="Use fastpath first.\n")
    oid = git(history, "rev-parse", "HEAD:guide.md").decode().strip()
    blob = history / ".git" / "objects" / oid[:2] / oid[2:]
    blob.chmod(stat.S_IWRITE)
    blob.unlink()
    assert scan(history)["status"] == "INDETERMINATE"
