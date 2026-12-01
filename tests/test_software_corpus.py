import json
import subprocess
from dataclasses import replace

import pytest

from validation import lexinorm_software_corpus as corpus


def test_git_notes_keep_bullets_and_physical_lines():
    raw = (
        b"Release title\r\n=============\r\n"
        b" * A first line\r\n   continues here.\r\n"
        b"    deep sample omitted\r\n   orphan continuation omitted\r\n"
        b"\r\n * Exclude a `sample`.\r\n"
    )
    assert corpus.extract(raw, "git", ".txt") == "A first line\ncontinues here."


@pytest.mark.parametrize(
    ("suffix", "source"),
    [
        (
            ".rst",
            b"Title\n=====\n\nActual prose.\n\n.. code-block:: text\n\n   example\n",
        ),
        (
            ".md",
            b"---\ntitle: front matter\n---\nActual prose.\n\n```text\nexample\n```\n",
        ),
    ],
)
def test_shared_markup_handling(suffix, source):
    assert corpus.extract(source, "llvm", suffix) == "Actual prose."


def test_all_regular_tracked_files_and_empty_extract(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()

    def git(*args):
        return subprocess.check_output(
            ["git", "-c", f"safe.directory={repo.as_posix()}", "-C", str(repo), *args],
            text=True,
        ).strip()

    git("init", "--quiet")
    (repo / "docs").mkdir()
    (repo / "LICENSE").write_bytes(b"fixture terms\n")
    (repo / "docs/a.rst").write_bytes(b"First usable sentence.\n")
    (repo / "docs/z.md").write_bytes(b"# Empty body\n")
    (repo / "docs/other.ini").write_bytes(b"Do not select this suffix.\n")
    git("add", ".")
    git(
        "-c",
        "user.name=Fixture",
        "-c",
        "user.email=fixture@example.test",
        "commit",
        "--quiet",
        "-m",
        "Fixture",
    )
    (repo / "docs/a.rst").write_bytes(b"Working tree edit must be ignored.\n")
    release = corpus.RELEASES[1]
    source = replace(
        release.source,
        root="docs/",
        revision=git("rev-parse", "HEAD"),
        tree=git("rev-parse", "HEAD^{tree}"),
    )
    monkeypatch.setattr(
        corpus, "RELEASES", [replace(release, source=source, license_path="LICENSE")]
    )
    output = tmp_path / "output"
    corpus.build({"llvm": repo}, output)
    manifest = json.loads((output / "provenance.json").read_bytes())
    assert manifest["sources"][0]["eligible_files"] == 2
    assert manifest["sources"][0]["empty_documents"] == 1
    assert json.loads((output / "corpus.jsonl").read_bytes()) == {
        "id": "llvm:docs/a.rst",
        "text": "First usable sentence.",
    }
