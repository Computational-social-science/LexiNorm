import hashlib
import json
import subprocess
from dataclasses import replace
from zipfile import ZipFile

import pytest

from validation import lexinorm_context_corpus as corpus


def test_extract_markdown():
    raw = b"""---
secret front matter
---
# Hidden heading

First prose line.
Physical continuation.

~~~sh
hidden code
~~~
%% not inside a fence
<!--
hidden comment
-->
<pre>
hidden html code

still hidden html code
</pre>
{{< include "some file" >}}
Words `marked` between.
Final plain prose.
"""
    assert (
        corpus.extract(raw, ".md") == "First prose line.\nPhysical continuation.\n\n"
        "%% not inside a fence\n\nFinal plain prose."
    )
    assert corpus.extract(b"---\nsecret forever\n", ".md") == ""


def test_extract_restructuredtext():
    raw = b"""Hidden heading
==============

First prose paragraph.

.. code-block:: python

    hidden code
>>> print(some_example)
example output text

Second prose paragraph.

Paragraph with a :ref:`markup target`.
"""
    assert (
        corpus.extract(raw, ".txt")
        == "First prose paragraph.\n\nSecond prose paragraph."
    )
    with pytest.raises(UnicodeDecodeError):
        corpus.extract(b"\xff", ".txt")


def test_git_replay_selection_integrity_and_empty_skip(tmp_path, monkeypatch):
    repo = tmp_path / "source"
    repo.mkdir()

    def git(*args: str) -> str:
        return subprocess.check_output(
            ["git", "-c", f"safe.directory={repo.as_posix()}", "-C", str(repo), *args],
            text=True,
        ).strip()

    git("init", "--quiet")
    for path, body in {
        "LICENSE": "planted license",
        "docs/topics/a.txt": "First prose line.\n\nSecond prose paragraph.",
        "docs/topics/b.txt": ".. only an ignored directive",
        "docs/topics/n/c.txt": "Eligible beyond the cap.",
        "docs/topics/a.md": "Ineligible suffix.",
        "docs/outside.txt": "Ineligible directory.",
    }.items():
        dest = repo / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(body.encode("utf-8"))
    git("add", ".")
    git(
        "-c",
        "user.name=Fixture",
        "-c",
        "user.email=fixture@example.invalid",
        "-c",
        "commit.gpgSign=false",
        "commit",
        "--quiet",
        "-m",
        "pin fixture",
    )
    source = replace(
        corpus.SOURCES[0],
        revision=git("rev-parse", "HEAD"),
        tree=git("rev-parse", "HEAD^{tree}"),
    )
    (repo / "docs/topics/a.txt").write_bytes(b"Untracked working copy changes.")
    monkeypatch.setattr(corpus, "SOURCES", (source,))
    monkeypatch.setattr(corpus, "LIMIT", 2)
    for name in ("first", "second"):
        corpus.build({source.name: repo}, tmp_path / name)
    out = tmp_path / "first"
    data = (out / "corpus.jsonl").read_bytes()
    assert json.loads(data) == {
        "id": "django:docs/topics/a.txt",
        "text": "First prose line.\n\nSecond prose paragraph.",
    }
    meta = json.loads((out / "provenance.json").read_bytes())
    assert meta["corpus"]["sha256"] == hashlib.sha256(data).hexdigest()
    item = meta["sources"][0]
    assert (
        item["eligible_files"],
        item["selected_files"],
        item["empty_selected_documents"],
    ) == (3, 2, 1)
    assert item["documents"][0]["git_blob_sha1"] == git(
        "rev-parse", "HEAD:docs/topics/a.txt"
    )
    assert (out / "django-LICENSE.txt").read_bytes() == b"planted license"
    for path in out.iterdir():
        assert path.read_bytes() == (tmp_path / "second" / path.name).read_bytes()

    # Generate a separate source witness from native Git tree and blob output.
    archive = tmp_path / "source.zip"
    tree_data = {}
    specs = {"": source.tree, "docs": "HEAD:docs", "docs/topics": "HEAD:docs/topics"}
    for key, ref in specs.items():
        entries = []
        flags = ("-rt",) if key == "docs/topics" else ()
        for line in git("ls-tree", *flags, ref).splitlines():
            fields, path = line.split("\t", 1)
            mode, kind, oid = fields.split()
            entries.append({"mode": mode, "type": kind, "sha": oid, "path": path})
        tree_data[key] = {
            "sha": git("rev-parse", ref),
            "truncated": False,
            "tree": entries,
        }
    inventory = archive.with_suffix(".trees.json")
    inventory.write_text(json.dumps(tree_data), encoding="utf-8")
    prefix = f"django-{source.revision}/"
    first_path = "docs/topics/a.txt"
    second_path = "docs/topics/b.txt"
    for corrupt in (None, first_path):
        with ZipFile(archive, "w") as z:
            for path in ("LICENSE", first_path, second_path):
                raw = (
                    "substituted blob content"
                    if path == corrupt
                    else git("show", f"HEAD:{path}")
                )
                z.writestr(prefix + path, raw)
        if corrupt:
            with pytest.raises(ValueError, match="incorrect bytes for Git blob"):
                corpus.build({source.name: archive}, tmp_path / "corrupt")
        else:
            corpus.build({source.name: archive}, tmp_path / "archive")
            for path in out.iterdir():
                assert (
                    path.read_bytes() == (tmp_path / "archive" / path.name).read_bytes()
                )

    tree_data["docs/topics"]["tree"].pop()
    inventory.write_text(json.dumps(tree_data), encoding="utf-8")
    with pytest.raises(ValueError, match="invalid tree bytes"):
        corpus.build({source.name: archive}, tmp_path / "corrupt-tree")
